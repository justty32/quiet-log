#!/usr/bin/env python3
# proc_win.py: the Windows backend of the family "proc" with processes: start, become, end, idents and waits (short own processes, at most 15 s).
import os, subprocess, sys, tempfile, textwrap, threading, time, unittest, unittest.mock

sys.dont_write_bytecode = True
from file import Case, PLAT, only  # noqa: E402  (test/plat/file.py; it puts lib/ on the path)
import plat  # noqa: E402
import platproc  # noqa: E402

HEAD = '''import os, sys, time, threading
sys.dont_write_bytecode = True
sys.path.insert(0, %r)
import platproc
from platproc import Launch
def go(code, stdout='same', apart=False):
    return platproc.start(Launch([sys.executable, '-c', HEAD + code]), None, None, stdout, 'same', apart)
''' % PLAT
HEAD = 'HEAD = %r\n' % HEAD + HEAD
SLEEP = 'import time; time.sleep(15)'
FAMILY = 'q = go("time.sleep(15)"); r = __import__("subprocess").Popen([sys.executable, "-c", %r]); print(q.pid, r.pid, flush=True)\n' % SLEEP


class Everywhere(unittest.TestCase):
    def test_the_other_systems_stubs(self):
        """What win/b_proc.py takes from the posix file can be loaded and used under the name of Windows."""
        with unittest.mock.patch.object(sys, 'platform', 'win32'):
            b = plat._load(os.path.join(plat.HERE, 'win', 'b_proc.py'), 'plat_win_b_proc_test')
            for kind in ('folder', 'program', 'tool'):
                self.assertEqual(b.stub_target(b.stub_text('$AOS_HOME/lib/a', kind)), ('$AOS_HOME/lib/a', kind))


@only(plat.WINDOWS)
class Proc(Case):
    def setUp(self):
        super().setUp()
        self.ps = []
        self.addCleanup(lambda: [platproc.end(p, tree=False) for p in self.ps])

    def go(self, code, env=None, stdout='pipe', apart=False, cwd=None, head=True, stdin=None, **more):
        launch = platproc.Launch([sys.executable, '-c', (HEAD if head else '') + textwrap.dedent(code)], env, **more)
        p = platproc.start(launch, cwd, stdin, stdout, 'same', apart)
        self.ps.append(p)
        if p.stdout:
            self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait, 5)
        return p

    def line(self, p):
        return p.stdout.readline().decode().strip()

    def gone(self, x, limit=3):
        return platproc.wait_end(x, limit) and not platproc.alive(x)

    def family(self, then='time.sleep(15)'):
        p = self.go(FAMILY + then)
        return (p, *(platproc.ident(int(x)) for x in self.line(p).split()))

    def test_env(self):
        p = self.go('import socket, sys; socket.socket().close(); print(sys.stdout.encoding, chr(0x4e2d))', env={}, head=False)
        self.assertEqual(self.line(p), 'utf-8 \u4e2d')
        self.assertEqual(platproc.reap(p), 0)

    def test_what_cannot_be_started(self):
        for more in (dict(keep=(3,)), dict(extra={'before': print})):
            self.assertRaises(plat.NotHere, self.go, '1', **more)
        for argv, more in ((['no-such-program'], {}), (['x'], dict(program='cmd.exe')), ([os.path.join(self.d, 'none.exe')], {}), (['cmd'], dict(env={'PATH': self.d}))):
            self.assertRaises(FileNotFoundError, platproc.start, platproc.Launch(argv, **more), self.d, None, None, None)
        self.assertRaises(plat.NotHere, platproc.start, platproc.Launch(['bash', '-c', 'x']), None, None, None, None)

    def test_the_three_streams(self):
        code = 'import os, sys; sys.stdout.write("o" + sys.stdin.read()); sys.stdout.flush(); sys.stderr.write("e")'
        launch = platproc.Launch([sys.executable, '-c', code])
        with platproc.start(launch, self.d, 'pipe', 'pipe', 'stdout') as p:
            self.assertEqual(p.communicate(b'i', timeout=9), (b'oie', None))
        with platproc.start(launch, None, None, 'pipe', 'pipe') as p:
            self.assertEqual(p.communicate(timeout=9), (b'o', b'e'))
        with tempfile.TemporaryFile() as f:
            f.write(b'f')
            f.seek(0)
            with platproc.start(launch, None, f, 'pipe', None) as p:
                self.assertEqual(p.communicate(timeout=9), (b'of', None))
        r = subprocess.run([sys.executable, '-c', HEAD + 'platproc.start(Launch([sys.executable, "-c", %r]), None, "same", "same", "same").wait(9)' % code],
                           input=b's', capture_output=True, timeout=15)
        self.assertEqual((r.stdout, r.stderr), (b'os', b'e'))

    def test_program_and_a_bare_name(self):
        code = 'import sys; print(sys.orig_argv[0], flush=True)'
        with platproc.start(platproc.Launch(['zero', '-c', code], program=sys.executable), None, None, 'pipe', 'same') as p:
            self.assertEqual(self.line(p), 'zero')
        with platproc.start(platproc.Launch(['cmd', '/c', 'exit 4']), self.d, None, None, None) as p:
            self.assertEqual(p.wait(9), 4)

    def test_ident_and_waiting(self):
        p = self.go('time.sleep(0.6)')
        i = platproc.ident(p.pid)
        self.assertIs(type(i[1]), str)
        self.assertTrue(platproc.alive(i) and platproc.alive(list(i)) and not platproc.exited(p))
        for other in ((i[0], i[1] + '1'), (i[0], ''), (i[0], '\u0661'), (i[0], 'x')):
            self.assertFalse(platproc.alive(other))
            self.assertTrue(platproc.wait_end(other, None))
        self.assertFalse(platproc.wait_end(i, 0.05) or platproc.wait_end(i, 0) or platproc.wait_end(i, -1))
        self.assertTrue(platproc.wait_end(i, None))
        self.assertTrue(platproc.exited(p) and p.returncode is None)
        self.assertIsNone(platproc.ident(p.pid))      # p holds a handle, so the pid is still taken
        self.assertEqual((platproc.reap(p), platproc.reap(p)), (0, 0))
        self.assertTrue(platproc.exited(p))
        self.assertRaises(OSError, platproc.wait_end, (4, '1'), 0)      # the system's own process

    def test_a_wait_that_fails_is_no_end(self):
        k, x = plat.part('win', 'sys32').k, platproc.ident(os.getpid())
        with unittest.mock.patch.object(k, 'WaitForSingleObject', lambda h, ms: 0xffffffff):
            self.assertRaises(OSError, platproc.wait_end, x, 0)
            self.assertTrue(platproc.alive(x))

    def test_end_takes_the_tree(self):
        for by in ('what start gave', 'an ident', 'a list', 'another process', 'tree=False'):
            with self.subTest(by=by):
                p, a, b = self.family()
                x = platproc.ident(p.pid)
                if by == 'another process':
                    n = int(self.line(self.go('print(platproc.end(%r))' % (x,))))
                else:
                    n = platproc.end({'what start gave': p, 'an ident': x, 'a list': [list(x)], 'tree=False': p}[by], by != 'tree=False')
                self.assertEqual(n, 0 if by == 'tree=False' else 2)
                self.assertEqual(platproc.reap(p), -9)
                self.assertFalse(any(map(platproc.alive, (x, a, b))))
                self.assertEqual(platproc.end(p), 0)
        self.assertRaises(ValueError, platproc.end, x, False)
        self.assertRaises(ValueError, platproc.end, [x], False)

    def test_end_of_one_that_made_its_own(self):
        """Not started by the layer, it has a record, an event and a job of its own, and is in none."""
        st = plat.part('win', 'started')
        code = HEAD + 'import plat\nsys.stdin.readline(); m = plat.part("win", "started").mine(); r = subprocess.Popen([sys.executable, "-c", %r]); ' % SLEEP + \
            'print(r.pid, m is plat.part("win", "started").mine(), st_event(m), flush=True); time.sleep(15)'
        code = 'import subprocess\ndef st_event(m): return plat.part("win", "sys32").k.WaitForSingleObject(m.event, 300)\n' + code
        for taken in (False, True):
            with self.subTest(taken=taken):
                env = {n: v for n, v in os.environ.items() if n != st.VAR}
                p = subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
                self.addCleanup(p.stdout.close)
                self.addCleanup(p.kill)
                x = platproc.ident(p.pid)
                if taken:      # another program was first with the names, says it is that process and asks it to stop
                    other = st.make(st.by_pid_word((x[0], int(x[1]))))
                    self.addCleanup(other.close)
                    other.about.first[:] = other.about.now[:] = (x[0], int(x[1]))
                    st.k.SetEvent(other.event)
                p.stdin.write(b'\n')
                p.stdin.close()
                pid, same, asked = self.line(p).split()
                self.assertEqual((same, asked), ('True', '258'))      # 258: nobody asked
                a = platproc.ident(int(pid))
                self.assertEqual(platproc.end(x), 1)
                self.assertTrue(self.gone(x, 0) and self.gone(a, 0))

    def test_a_leader_that_has_ended(self):
        p, a, b = self.family('os._exit(3)')      # not reaped: the job still has the others
        self.assertTrue(platproc.wait_end((p.pid, '0'), 1) and p.wait(5) == 3)
        p.aos_lock = threading.Lock()
        self.assertEqual((platproc.end(p), platproc.end(p, tree=False)), (0, 0))      # reaped, and it has the lock: left alone
        self.assertTrue(platproc.alive(a) and platproc.alive(b))
        del p.aos_lock
        self.assertEqual(platproc.end(p), 0)
        self.assertTrue(platproc.alive(a) and platproc.alive(b))
        platproc.end(p, tree=False)
        platproc.end(p, tree=False)
        self.assertTrue(self.gone(a) and self.gone(b))

    def test_end_of_what_was_not_started_here(self):
        code = 'import subprocess, sys, time; q = subprocess.Popen([sys.executable, "-c", %r]); print(q.pid, flush=True); time.sleep(15)' % SLEEP
        with subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE) as p:
            kid = platproc.ident(int(self.line(p)))
            x = platproc.ident(p.pid)
            self.assertEqual(platproc.end([(x[0], x[1] + '1')]), 0)
            self.assertTrue(platproc.alive(x))
            self.assertGreaterEqual(platproc.end(x), 1)
            self.assertFalse(platproc.alive(kid) or platproc.alive(x))
            self.assertEqual(p.wait(5), 0xFFFFFFF7)      # a plain Popen gives the number as Windows does
        self.assertEqual(platproc.end(kid), 0)

    def test_it_outlives_its_starter_and_is_found_again(self):
        for apart in (False, True):
            with self.subTest(apart=apart):
                inner = '__import__("subprocess").Popen([sys.executable, "-c", %r]); time.sleep(15)' % SLEEP
                r = subprocess.run([sys.executable, '-c', HEAD + 'print(go(%r, None, %r).pid)' % (inner, apart)], stdout=subprocess.PIPE, timeout=15)
                kid = platproc.ident(int(r.stdout))
                time.sleep(0.5)
                self.assertTrue(platproc.alive(kid))
                self.assertEqual(platproc.end(kid), 1)
                self.assertTrue(self.gone(kid))

    def test_become(self):
        p = self.go('platproc.become(Launch(["zero", "-c", "import os, sys; print(os.getpid(), os.environ.get(\'A\'), sys.orig_argv[0], flush=True); sys.exit(9)"], '
                    '{"A": "1"}, program=sys.executable))')
        pid, a, zero = self.line(p).split()
        self.assertNotEqual(int(pid), p.pid)
        self.assertEqual((a, zero, platproc.reap(p)), ('1', 'zero', 9))
        p = self.go('try: platproc.become(Launch(["none"], program="none"))\nexcept OSError as e: print(type(e).__name__, flush=True)')
        self.assertEqual((self.line(p), platproc.reap(p)), ('FileNotFoundError', 0))
        p = self.go('platproc.become(Launch([sys.executable, "-c", "import os, time; print(os.getpid(), flush=True); time.sleep(15)"]))')
        x = platproc.ident(int(self.line(p)))
        self.assertEqual(platproc.end(platproc.ident(p.pid)), 1)
        self.assertTrue(self.gone(x))

    def test_an_append_only_file_takes_the_output(self):
        import platfile
        with platfile.open_plain(self.path, 'a') as f:
            p = self.go('print("said", flush=True); go("print(2)").wait()', stdout=f)
            platproc.reap(p)
            f.write(b'mine\n')
        self.assertEqual(self.read(self.path), 'said\n2\nmine\n')

    def test_ask_stop_each_time(self):
        p = self.go('platproc.on_stop(lambda why: print(why, threading.current_thread().name, flush=True)); print("up", flush=True); time.sleep(15)')
        self.assertEqual(self.line(p), 'up')
        x = platproc.ident(p.pid)
        for who in (p, x, list(x), p):
            self.assertIs(platproc.ask_stop(who), True)
            self.assertEqual(self.line(p), 'stop on_stop')
        self.assertEqual(self.line(self.go('print(platproc.ask_stop(%r))' % (x,))), 'True')      # by one that did not start it
        self.assertEqual(self.line(p), 'stop on_stop')
        self.assertRaises(ProcessLookupError, platproc.ask_stop, (x[0], x[1] + '0'))
        self.assertRaises(PermissionError, platproc.ask_stop, (4, '1'))      # the system's own process
        platproc.end(p)
        p.wait(5)
        for who in (p, x):
            self.assertRaises(ProcessLookupError, platproc.ask_stop, who)

    def test_never_two_at_once(self):
        """A stop or a Ctrl-C that comes while fn runs is called after it, in whatever thread: fn is never inside itself or beside itself."""
        p = self.go("""
            import signal
            done, busy = threading.Event(), []
            def fn(why):
                busy.append(why); print('in', why, len(busy), flush=True); time.sleep(.3); done.set(); busy.pop(); print('out', flush=True)
            platproc.on_stop(fn); print('up', flush=True); sys.stdin.readline()
            signal.raise_signal(signal.SIGINT); signal.raise_signal(signal.SIGINT); time.sleep(15)""", stdin='pipe')
        self.addCleanup(p.stdin.close)
        self.assertEqual(self.line(p), 'up')
        x = platproc.ident(p.pid)
        self.assertIs(platproc.ask_stop(p), True)
        self.assertEqual(self.line(p), 'in stop 1')
        self.assertIs(platproc.ask_stop(x), True)      # as kernlib.terminate does with one taken back
        p.stdin.write(b'\n')
        p.stdin.flush()
        said = [self.line(p) for _ in range(7)]
        self.assertEqual(said[::2], ['out'] * 4)
        self.assertEqual(sorted(said[1::2]), ['in interrupt 1'] * 2 + ['in stop 1'])
        platproc.end(p)

    def test_nobody_listens(self):
        p, a, b = self.family()
        for who in (p, platproc.ident(p.pid), a, b):
            self.assertIs(platproc.ask_stop(who), False)
        self.assertTrue(platproc.alive(a) and platproc.alive(b))
        platproc.end(p)

    def test_ask_stop_the_group(self):
        """Told: the program and what it started by hand. Not told: what it started with start; that is its own to stop."""
        say = 'platproc.on_stop(lambda why: print(%r, flush=True)); print("up", flush=True); time.sleep(15)'
        p = self.go(say.replace('time.sleep(15)', '') % 'top' + 'sys.stdin.close(); q = go(%r); r = __import__("subprocess").Popen([sys.executable, "-c", HEAD + %r]); time.sleep(15)'
                    % (say % 'apart', say % 'by hand'))
        self.assertEqual([self.line(p) for _ in range(3)], ['up'] * 3)
        self.assertIs(platproc.ask_stop(p), True)
        self.assertEqual(sorted(self.line(p) for _ in range(2)), ['by hand', 'top'])
        platproc.end(p)
        self.assertEqual(p.stdout.read(), b'')

    def test_ask_stop_of_what_it_became(self):
        """What the first one would do at a stop goes with it; the new one is told by the pid of either."""
        inner = 'platproc.on_stop(lambda why: print("inner", flush=True)); print(os.getpid(), flush=True); time.sleep(15)'
        p = self.go('platproc.on_stop(lambda why: print("outer", flush=True)); platproc.become(Launch([sys.executable, "-c", HEAD + %r]))' % inner)
        new = platproc.ident(int(self.line(p)))
        for who in (p, platproc.ident(p.pid), new):
            self.assertIs(platproc.ask_stop(who), True)
            self.assertEqual(self.line(p), 'inner')
        platproc.end(p)
        self.assertEqual(p.stdout.read(), b'')      # and nothing from the first one

    def test_leaving_from_on_stop(self):
        """SystemExit ends the process, also while the main thread sits in a wait, and what it started; not what is apart."""
        p = self.go("""
            def fn(why): raise SystemExit(143)
            q, a = go("time.sleep(15)"), go("time.sleep(15)", apart=True)
            platproc.on_stop(fn, interrupt=False); print(q.pid, a.pid, flush=True); q.wait()""")
        q, a = (platproc.ident(int(x)) for x in self.line(p).split())
        self.addCleanup(platproc.end, a)
        self.assertIs(platproc.ask_stop(p), True)
        self.assertEqual(p.wait(5), 143)
        self.assertTrue(self.gone(q) and platproc.alive(a))

    def test_time_limit(self):
        hit = threading.Event()
        platproc.time_limit(0.05, hit.set)
        self.assertTrue(hit.wait(3))
        hit.clear()
        x = platproc.time_limit(0.2, hit.set)
        x.stop()
        x.stop()
        self.assertFalse(hit.wait(0.4))


if __name__ == '__main__':
    unittest.main()
