#!/usr/bin/env python3
# powershell.py: the promises of the tool powershell, on Windows itself (short own processes, about a minute; a name of a test runs that one).
import json, os, re, subprocess, sys, tempfile, time, unittest

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, os.path.join(REPO, 'lib', 'base', 'plat'))
import plat  # noqa: E402
import platproc  # noqa: E402

TOOL = os.path.join(REPO, 'tool', 'base', 'powershell', '.exec')
PY = "& '%s'" % sys.executable
PING = "$p = Start-Process ping -ArgumentList '-n','40','127.0.0.1' -WindowStyle Hidden -PassThru; "


def run(tool, a, more=(), cwd=None, env=None):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-B', tool, *more], input=json.dumps(a).encode(), capture_output=True, cwd=cwd,
                       env={**os.environ, **(env or {})}, timeout=60)
    assert r.stderr == b'', r.stderr
    return r.returncode, r.stdout.decode('utf-8')


@unittest.skipIf(plat.rules() != plat.WINDOWS, 'only on Windows')
class PowerShell(unittest.TestCase):
    def ps(self, command, more=(), cwd=None, env=None, **a):
        return run(TOOL, dict(a, command=command), more, cwd, env)

    def gone(self, pid):
        end = time.monotonic() + 5
        while platproc.ident(pid) and time.monotonic() < end:
            time.sleep(0.05)
        return platproc.ident(pid) is None

    def pid(self, text):
        return int(re.search(r'pid (\d+)', text)[1])

    def test_output_and_codes(self):
        self.assertEqual(self.ps('"first \u4e2d\u6587"\nWrite-Output ("second " + (1+1))'), (0, 'first \u4e2d\u6587\nsecond 2\nexit: 0\n'))
        self.assertEqual(self.ps('cmd /c "exit 3"'), (1, 'exit: 3\n'))
        self.assertEqual(self.ps('"before"; exit 5'), (1, 'before\nexit: 5\n'))
        rc, t = self.ps('Get-Item nothere')
        self.assertTrue(rc == 1 and 'nothere' in t and 'CLIXML' not in t and t.endswith('exit: 1\n'), t)
        rc, t = self.ps('if ($true) {')
        self.assertTrue(rc == 1 and '\ufffd' not in t and t.endswith('exit: 1\n'), t)

    def test_cwd_and_stdin(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.join(os.path.realpath(d), '\u4e2d dir')
            os.mkdir(d)
            self.assertEqual(self.ps('(Get-Location).Path; [Console]::In.ReadToEnd().Length', cwd=d), (0, d + '\n0\nexit: 0\n'))

    def test_no_tokens(self):
        env = {'GITHUB_TOKEN': 'S3cret-1', 'ANTHROPIC_API_KEY': 'S3cret-2', 'DB_PASSWORD': 'S3cret-3', 'OTHER': 'S3cret-4', 'AOS_HOME': 'here'}
        t = self.ps('Get-ChildItem env: | % { "$($_.Name)=$($_.Value)" }', env=env)[1]
        self.assertNotIn('S3cret', t)
        self.assertIn('AOS_HOME=here', t)
        self.assertEqual(self.ps('"[$env:GITHUB_TOKEN$env:DB_PASSWORD]"', more=['GITHUB_TOKEN'], env=env), (0, '[S3cret-1]\nexit: 0\n'))

    def test_the_lines_of_the_handbook(self):
        """The four names as sh has them, JSON by stdin, words with spaces and with signs."""
        env = {'AOS_HOME': r'C:\a b', 'AOS_AGENT_SELF': r'C:\r\x', 'AOS_KERNEL': r'C:\r'}
        say = PY + ' -X utf8 -c "import sys; print(sys.stdin.read().strip(), sys.argv[1:])"'
        self.assertEqual(self.ps('"$AOS_AGENT_SELF|$AOS_HOME/doc|$env:AOS_KERNEL"; echo \'{"a": "\u4e2d c"}\' | %s "$AOS_KERNEL" \'two words\' \'a%%PATH%%b\' \'e&f\'' % say, env=env),
                         (0, 'C:\\r\\x|C:\\a b/doc|C:\\r\n{"a": "\u4e2d c"} [\'C:\\\\r\', \'two words\', \'a%PATH%b\', \'e&f\']\nexit: 0\n'))

    def test_what_it_started_ends(self):
        rc, t = self.ps(PING + '"pid $($p.Id)"')
        self.assertTrue(rc == 0 and self.gone(self.pid(t)), t)
        began = time.monotonic()
        rc, t = self.ps(PING + '"pid $($p.Id)"; Start-Sleep 60', timeout=3)
        self.assertTrue(rc == 1 and t.endswith('timeout after 3 s: the command and everything it started were ended\n'), t)
        self.assertTrue(self.gone(self.pid(t)) and time.monotonic() - began < 12)
        rc, t = self.ps("Start-Process ping -ArgumentList '-n','40','127.0.0.1' -NoNewWindow; 'over'")      # it holds the output open
        self.assertTrue('over' in t and '[note] the command ended, but programs it started' in t and t.endswith('exit: 0\n'), t)

    def test_ends_with_the_agent(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'pid')
            a = json.dumps({'command': PING + "Set-Content '%s' $p.Id; Start-Sleep 60" % f})
            code = 'import subprocess, sys; subprocess.run([sys.executable, "-B", %r], input=%r.encode())' % (TOOL, a)
            p = platproc.start(platproc.Launch([sys.executable, '-c', code]), None, None, None, None)
            self.addCleanup(platproc.end, p, False)
            end = time.monotonic() + 20
            while not (os.path.exists(f) and os.path.getsize(f)) and time.monotonic() < end:
                time.sleep(0.1)
            with open(f) as fh:
                pid = int(fh.read())
            self.assertTrue(platproc.ident(pid))
            platproc.end(p)
            p.wait(5)
            self.assertTrue(self.gone(pid))

    def test_long_output(self):
        t = self.ps('1..3000 | % { "line $_ \u4e2d\u6587" }')[1]
        self.assertTrue(t.startswith('line 1 \u4e2d\u6587\n') and t.endswith('line 3000 \u4e2d\u6587\nexit: 0\n') and 15000 < len(t.encode()) < 17000)
        self.assertRegex(t, r'(?m)^\[\.\.\. \d+ bytes left out of \d+ \.\.\.\]$')

    def test_refused(self):
        for a, word in ((dict(command='1', timeout=291), 'at most 290'), (dict(command=' '), 'empty'), (dict(command='#' + 'x' * 33000), 'too long')):
            self.assertIn(word, run(TOOL, a)[1])

    def test_shell_refuses(self):
        rc, t = run(os.path.join(REPO, 'tool', 'base', 'shell', '.exec'), {'command': 'echo hi'})
        self.assertTrue(rc == 1 and t.startswith('shell: error: NotHere') and 'powershell' in t, t)


if __name__ == '__main__':
    unittest.main()
