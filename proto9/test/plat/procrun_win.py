#!/usr/bin/env python3
# procrun_win.py: the Windows backend's argv_of, runnable and one_line, and stubs run without a sh.
import json, os, subprocess, sys, unittest
from unittest import mock

sys.dont_write_bytecode = True
from file import Case, only  # noqa: E402  (test/plat/file.py; it puts lib/ on the path)
import plat  # noqa: E402
import platproc  # noqa: E402

TELL = '#!/usr/bin/env python3\nimport json, os, sys\nprint(json.dumps([sys.argv, __name__, sys.path[0], os.environ.get("AOS_OBJ"), os.environ.get("AOS_OP")]))\nsys.exit(7)\n'
WORDS = ['a b', '', "'", '"', '$x', '%PATH%', '\u4e2d', '-n', '*', 'c:\\d e\\']


class Everywhere(unittest.TestCase):
    def test_it_loads(self):
        said = plat._load(os.path.join(plat.HERE, 'win', 'b_proc.py'), 'plat_win_proc').caps()
        self.assertLessEqual(set(said), set(plat._names('proc')))


@only(plat.WINDOWS)
class Run(Case):
    def setUp(self):
        super().setUp()
        self.home = os.path.join(self.d, 'the home')
        os.makedirs(os.path.join(self.home, 'lib', 'tool'))
        patch = mock.patch.dict(os.environ, AOS_HOME=self.home)
        patch.start()
        self.addCleanup(patch.stop)
        self.prog = self.put('the home/lib/prog', TELL)

    def put(self, name, text):
        p = os.path.join(self.d, *name.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        return p

    def run_(self, file, *words):
        r = subprocess.run(platproc.argv_of(file, words), capture_output=True, timeout=20)
        return r.returncode, r.stdout.decode('utf-8'), r.stderr.decode('utf-8', 'replace')

    def test_a_python_file(self):
        self.assertEqual(platproc.argv_of(self.prog, ('a',)), [sys.executable, self.prog, 'a'])
        self.assertEqual(platproc.argv_of(self.put('i', '#!/usr/bin/python3 -I\r\n')), [sys.executable, '-I', os.path.join(self.d, 'i')])
        self.assertEqual(platproc.argv_of(self.put('s', '#!/usr/bin/env -S python3.12 -u\n'))[:2], [sys.executable, '-u'])
        code, out, _ = self.run_(self.prog, *WORDS)
        self.assertEqual((code, json.loads(out)[0]), (7, [self.prog, *WORDS]))

    def test_no_sh(self):
        for name in ('sh', 'bash', 'BASH.exe'):
            self.assertRaises(plat.NotHere, platproc.argv_of, name, ['-c', 'x'])
        for line in ('#!/bin/sh', '#!/usr/bin/env bash', '#! /bin/bash -e'):
            p = self.put('x.sh', line + '\necho\n')
            self.assertTrue(platproc.runnable(p))
            with self.assertRaises(plat.NotHere) as got:
                platproc.argv_of(p)
            self.assertEqual(got.exception.cap, plat.SH)
            self.assertIn(p, str(got.exception))

    def test_names_and_other_programs(self):
        self.assertEqual(platproc.argv_of('cmd', ['/c'])[0].lower(), os.path.join(os.environ['SYSTEMROOT'], 'system32', 'cmd.exe').lower())
        self.put('here.cmd', '@echo here\r\n')
        old = os.getcwd()
        os.chdir(self.d)
        try:
            self.assertRaises(FileNotFoundError, platproc.argv_of, 'here')
            with mock.patch.dict(os.environ, PATH='.;%s' % self.home):
                self.assertRaises(FileNotFoundError, platproc.argv_of, 'here')
        finally:
            os.chdir(old)
        self.assertEqual(self.run_(self.put('w.cmd', '@echo [%~1]\r\n@exit 3\r\n'), 'a b')[:2], (3, '[a b]\r\n'))
        self.assertRaises(OSError, platproc.argv_of, os.path.join(self.d, 'w.cmd'), ['a&calc'])
        self.assertRaises(OSError, platproc.argv_of, self.put('text', 'hello'))
        self.assertRaises(FileNotFoundError, platproc.argv_of, os.path.join(self.d, 'none'))
        self.assertRaises(FileNotFoundError, platproc.argv_of, self.put('odd', '#!/usr/bin/env no-such-program-x\n'))
        self.assertRaises(FileNotFoundError, platproc.argv_of, self.put('odd2', '#!\n'))

    def test_runnable(self):
        self.assertTrue(platproc.runnable(self.prog) and platproc.runnable(sys.executable) and platproc.runnable(self.put('x.CMD', '')))
        for p in (self.d, self.put('text', 'hello'), self.put('t.py', 'x = 1\n'), os.path.join(self.d, 'none'), '', 'a\0b'):
            self.assertIs(platproc.runnable(p), False, p)

    def test_a_folder_stub(self):
        for rest, target in (('$AOS_HOME/lib/prog', self.prog), (self.prog, self.prog)):
            for end in ('\n', '\r\n'):
                p = self.put('a proc \u4e2d/.exec', platproc.stub_text(rest).replace('\n', end))
                code, out, err = self.run_(p, *WORDS)
                argv, name, first, obj, op = json.loads(out)
                self.assertEqual((code, err, argv[1:], name, op), (7, '', WORDS, '__main__', 'exec'))
                for got, want in ((argv[0], target), (first, os.path.dirname(target)), (obj, os.path.dirname(p))):
                    self.assertEqual(os.path.realpath(got), os.path.realpath(want))

    def test_a_folder_stub_is_the_main_program(self):
        self.put('the home/lib/two.py', 'Y = 2\n')
        prog = self.put('the home/lib/m', '#!/usr/bin/env python3\nimport atexit, pickle, sys, two\nclass A: pass\natexit.register(lambda: print("end", two.Y))\n'
                        'print(type(pickle.loads(pickle.dumps(A()))) is A, sys.modules["__main__"].A is A, __file__ == sys.argv[0])\nif sys.argv[1:]: raise ValueError("x")\n')
        p = self.put('p/.exec', platproc.stub_text(prog))
        self.assertEqual(self.run_(p)[:2], (0, 'True True True\r\nend 2\r\n'))
        code, _, err = self.run_(p, 'fail')
        self.assertEqual(code, 1)
        self.assertIn('%s", line 6' % prog, err)

    def test_a_folder_stub_of_no_python(self):
        self.put('the home/lib/c.cmd', '@echo %AOS_OP%\r\n@exit 5\r\n')
        self.assertEqual(self.run_(self.put('p/.exec', platproc.stub_text('$AOS_HOME/lib/c.cmd')))[:2], (5, 'exec\r\n'))
        code, _, err = self.run_(self.put('q/.exec', platproc.stub_text('$AOS_HOME/lib/none')))
        self.assertEqual((code, err.count('\n')), (126, 1))

    def test_program_and_tool_stubs(self):
        self.put('the home/lib/tool/.exec', TELL)
        self.put('the home/lib/tool/tooldef.json', '{"name": "\u4e2d"}\n')
        p, t = self.put('p', platproc.stub_text('$AOS_HOME/lib/prog', 'program')), self.put('t', platproc.stub_text('$AOS_HOME/lib/tool', 'tool'))
        self.assertEqual(json.loads(self.run_(p, 'x')[1])[0][1:], ['x'])
        self.assertEqual(self.run_(t, 'tooldef'), (0, '{"name": "\u4e2d"}\n', ''))
        self.put('the home/lib/100%/tooldef.json', '{}\n')
        self.assertEqual(self.run_(self.put('u', platproc.stub_text('$AOS_HOME/lib/100%', 'tool')), 'tooldef'), (0, '{}\n', ''))
        code, out, _ = self.run_(t, 'other')
        self.assertEqual((code, json.loads(out)[0][1:]), (7, ['other']))
        with mock.patch.dict(os.environ):
            del os.environ['AOS_HOME']
            self.assertRaises(OSError, platproc.argv_of, p)

    def test_stubs_in_a_circle(self):
        p = self.put('the home/lib/round', platproc.stub_text('$AOS_HOME/lib/round', 'program'))
        self.assertRaises(OSError, platproc.argv_of, p)

    def test_one_line_is_read_back(self):
        """By PowerShell for every word, by cmd for those the docstring says."""
        plain = ['a', 'a b', 'a,b', '@x', 'c:\\d\\e', '#', '(x)', ';', '\u4e2d', '--x=1', '{a}', '~', "it's", 'a;b', '&', '|']
        every = plain + ['$x', '%PATH%', '`', '!', '^', 'a\nb', 'c:\\d e\\', '', '\u2019', "'$'"]
        tell = self.put('tell.ps1', '$args | ForEach-Object { [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$_)) + "." }\n')
        ps = os.path.join(os.environ['SYSTEMROOT'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
        r = subprocess.run([ps, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', "& '%s' %s" % (tell, platproc.one_line(every))],
                           capture_output=True, timeout=30)
        import base64
        self.assertEqual([base64.b64decode(x.rstrip('.')).decode() for x in r.stdout.decode().split()], every, r.stderr)
        code = 'import sys, json; print(json.dumps(sys.argv[1:]))'
        cmd = self.put('c.cmd', '@"%s" -c "%s" %s\r\n' % (sys.executable, code, platproc.one_line(plain[:8])))
        self.assertEqual(json.loads(subprocess.run([cmd], capture_output=True, timeout=20).stdout), plain[:8])
        self.assertEqual(platproc.one_line(plain, strict=True), platproc.one_line(plain))
        for w in ('$x', '%PATH%', '`', '!', '^', 'a\nb', 'a"b', 'c:\\d e\\', '\\\\h\\s', '\u2019 "'):
            self.assertRaises(ValueError, platproc.one_line, ['a', w], strict=True)


if __name__ == '__main__':
    unittest.main()
