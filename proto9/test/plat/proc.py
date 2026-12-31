#!/usr/bin/env python3
# proc.py: platproc answers as the calls and texts it stands for: argv, lines, stubs; start, become, end, idents, waits, asking to stop, limits (short own processes).
import os, re, shlex, signal, subprocess, sys, tempfile, threading, time, unittest

sys.dont_write_bytecode = True
BASE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import aos_kill  # noqa: E402
import aos_procstat  # noqa: E402
import plat  # noqa: E402
import platproc  # noqa: E402

GUARD = ': "${AOS_HOME:?is not set: export AOS_HOME=<the aos install> and run again}"\n'
RESTS = ['lib/a', 'lib/a b', "lib/a'b", 'lib/a$b', 'lib/\u4e2d', 'lib/100%', 'lib/a"b']
ABSOLUTE = ['/opt/a', '/opt/a b', "/opt/a'b", '/opt/$x', '/opt/\u4e2d', '/opt/%', 'bare']
WORDS = [[], [''], ['a'], ['a b', "a'b", '$x', '"', '\u4e2d', '%', '\n', '-n', '*', '~']]


def needs(cap):
    """The case is only for a machine that has cap (run says NOT HERE else)."""
    def mark(f):
        f.cap = cap
        return f
    return mark


def old_folder(target):
    home = target.startswith('$AOS_HOME/')
    if not home:
        q = shlex.quote(target)
    elif re.fullmatch(r'[A-Za-z0-9._/+@%-]+', target[10:]):
        q = '"%s"' % target
    else:
        q = '"$AOS_HOME"/' + shlex.quote(target[10:])
    return ('#!/bin/sh\n# Runs %s of the aos install for this folder (aos-spec/proc/portable, "Links into the install").\n%s'
            'd=$(cd "$(dirname "$0")" && pwd) || exit 126\nAOS_OBJ=$d AOS_OP=exec exec %s "$@"\n') % (target, GUARD if home else '', q)


def old_file(rest, folder):
    what = 'the tool folder' if folder else 'the program'
    if not folder:
        return ('#!/bin/sh\n# Runs %s $AOS_HOME/%s of the aos install (aos-spec/proc/portable, "Links into the install").\n%s'
                'exec "$AOS_HOME/%s" "$@"\n') % (what, rest, GUARD, rest)
    return ('#!/bin/sh\n# Runs %s $AOS_HOME/%s of the aos install (aos-spec/proc/portable, "Links into the install"); '
            '`tooldef` prints its tooldef.json.\n%s[ "$1" = tooldef ] && exec cat "$AOS_HOME/%s/tooldef.json"\n'
            'exec "$AOS_HOME/%s/.exec" "$@"\n') % (what, rest, GUARD, rest, rest)


class Argv(unittest.TestCase):
    @needs(plat.SH)      # the list as it is, and shlex's line: posix (procrun_win.py has the others)
    def test_argv_of(self):
        for words in WORDS:
            for file in ('/x/y', 'ls', 'a b'):
                self.assertEqual(platproc.argv_of(file, words), [file, *words])
        self.assertEqual(platproc.argv_of('f'), ['f'])
        self.assertEqual(platproc.argv_of('f', ('a', 'b')), ['f', 'a', 'b'])
        given = ['a']
        got = platproc.argv_of('f', given)
        got.append('b')
        self.assertEqual(given, ['a'])

    def test_argv_of_starts(self):
        code = 'import sys; print(sys.argv[1:])'
        argv = platproc.argv_of(sys.executable, ['-c', code, 'a b', "'"])
        r = subprocess.run(argv, capture_output=True, text=True, timeout=20)
        self.assertEqual(r.stdout, str(['a b', "'"]) + '\n')

    @needs(plat.SH)
    def test_one_line(self):
        for words in WORDS:
            line = platproc.one_line(words)
            self.assertEqual(line, shlex.join(words))
            self.assertEqual(shlex.split(line), words)
            for w in words:
                self.assertEqual(platproc.one_line([w]), shlex.quote(w))
        self.assertEqual(platproc.one_line(iter(['a b'])), "'a b'")


class Runnable(unittest.TestCase):
    @needs(plat.SH)      # the execute bit
    def test_runnable(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'f')
            with open(f, 'w') as fh:
                fh.write('x')
            for mode in (0o600, 0o700):
                os.chmod(f, mode)
                self.assertIs(platproc.runnable(f), os.access(f, os.X_OK))
            self.assertIs(platproc.runnable(d), os.access(d, os.X_OK))
            self.assertFalse(platproc.runnable(os.path.join(d, 'none')))


class Stubs(unittest.TestCase):
    def test_folder(self):
        for t in ['$AOS_HOME/' + r for r in RESTS] + ABSOLUTE:
            self.assertEqual(platproc.stub_text(t), old_folder(t))
            self.assertEqual(platproc.stub_target(platproc.stub_text(t)), (t, 'folder'))

    def test_program_and_tool(self):
        for r in RESTS:
            for kind, folder in (('program', False), ('tool', True)):
                text = platproc.stub_text('$AOS_HOME/' + r, kind)
                self.assertEqual(text, old_file(r, folder))
                self.assertEqual(platproc.stub_target(text), ('$AOS_HOME/' + r, kind))

    def test_target_with_the_words_of_the_text(self):
        t = '/a of the aos install for this folder (aos-spec/proc/portable, "Links into the install").\n'
        self.assertEqual(platproc.stub_target(platproc.stub_text(t)), (t, 'folder'))

    def test_refused(self):
        self.assertRaises(ValueError, platproc.stub_text, '/a', 'program')
        self.assertRaises(ValueError, platproc.stub_text, '/a', 'tool')
        self.assertRaises(ValueError, platproc.stub_text, '$AOS_HOME/a', 'other')

    def test_no_stub(self):
        good = platproc.stub_text('$AOS_HOME/lib/a')
        for text in ('', '#!/bin/sh\n', '#!/bin/sh\necho\n', good + 'x', good[:-1], good.replace('exec exec', 'exec')):
            self.assertIsNone(platproc.stub_target(text))


# a child of its own session below a child of the group: prints both pids, then sleeps
FAMILY = ('import subprocess, sys, time; n = subprocess.DEVNULL; '
          'a = subprocess.Popen(["sleep", "30"], stdout=n); b = subprocess.Popen(["sleep", "30"], stdout=n, start_new_session=True); '
          'print(a.pid, b.pid, flush=True); time.sleep(30) if sys.argv[1] == "stay" else None')


def py(code, *args, **more):
    return platproc.start(platproc.Launch([sys.executable, '-c', code, *args], **more), None, None, 'pipe', 'pipe')


def gone(x, limit=5):
    end = time.time() + limit
    while platproc.alive(x):
        if time.time() > end:
            return False
        time.sleep(0.01)
    return True


class Processes(unittest.TestCase):
    """Every process started is this case's own, sleeps at most 30 s, and is ended by its ident."""

    def family(self, mode):
        p = py(FAMILY, mode)
        self.addCleanup(p.stderr.close)
        self.addCleanup(p.stdout.close)
        a, b = (platproc.ident(int(w)) for w in p.stdout.readline().split())
        self.addCleanup(p.wait, 10)
        self.addCleanup(platproc.end, [a, b])
        return p, a, b


@needs(plat.SH)      # posix programs, descriptors by number (proc_win.py has the others)
class Start(unittest.TestCase):
    def test_stdio_words(self):
        code = ('import os, sys; sys.stdout.write("o" + sys.stdin.read()); sys.stderr.write("e"); sys.stdout.flush(); '
                'sys.exit(os.getsid(0) != os.getpid())')
        launch = platproc.Launch([sys.executable, '-c', code])
        with platproc.start(launch, '/', 'pipe', 'pipe', 'stdout') as p:
            self.assertEqual(p.communicate(b'i', timeout=20), (b'oie', None))
            self.assertEqual(p.returncode, 0)      # a session of its own
        with platproc.start(launch, None, None, 'pipe', 'pipe') as p:
            self.assertEqual(p.communicate(timeout=20), (b'o', b'e'))
        with tempfile.TemporaryFile() as fh:
            fh.write(b'f')
            fh.seek(0)
            with platproc.start(launch, None, fh, 'pipe', None) as p:
                self.assertEqual(p.communicate(timeout=20), (b'of', None))
        outer = ('import sys; sys.path.insert(0, sys.argv[1]); import platproc; '
                 'platproc.start(platproc.Launch(["sh", "-c", "cat; echo e >&2"]), None, "same", "same", "same").wait(20)')
        r = subprocess.run([sys.executable, '-c', outer, os.path.join(BASE, 'plat')], input=b's', capture_output=True, timeout=30)
        self.assertEqual((r.stdout, r.stderr), (b's', b'e\n'))

    def test_env_keep_extra(self):
        r, w = os.pipe()
        os.set_blocking(r, False)
        code = 'import os, sys; os.write(int(sys.argv[1]), ("%s %s" % (os.environ.get("A"), os.environ.get("HOME"))).encode())'
        launch = platproc.Launch([sys.executable, '-c', code, str(w)], {'A': '1'}, keep=(w,),
                                 extra={'before': lambda: os.write(w, b'before ')})
        try:
            with platproc.start(launch, None, None, None, None) as p:
                self.assertEqual(p.wait(20), 0)
            self.assertEqual(os.read(r, 100), b'before 1 None')
        finally:
            os.close(r)
            os.close(w)

    def test_program_as_it_stands(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertRaises(FileNotFoundError, platproc.start, platproc.Launch(['ls'], program='ls'), d, None, None, None)
            with platproc.start(platproc.Launch(['zero', '-c', 'exit 4'], program='/bin/sh'), d, None, None, None) as p:
                self.assertEqual(p.wait(20), 4)

    def test_apart_outlives(self):
        code = ('import sys; sys.path.insert(0, sys.argv[1]); import platproc; '
                'p = platproc.start(platproc.Launch(["sleep", "30"]), None, None, None, None, apart=True); '
                'print(p.pid, flush=True)')
        r = subprocess.run([sys.executable, '-c', code, os.path.join(BASE, 'plat')], capture_output=True, text=True, timeout=20)
        x = platproc.ident(int(r.stdout))
        self.assertIsNotNone(x)
        platproc.end([x])
        self.assertTrue(gone(x))


@needs(plat.SH)      # posix programs, descriptors by number (proc_win.py has the others)
class Become(unittest.TestCase):
    def test_become(self):
        code = ('import os, sys; sys.path.insert(0, sys.argv[1]); import platproc; '
                'a, env, program = eval(sys.argv[2]); platproc.become(platproc.Launch(a, env, program=program))')
        env = {'A': '1', 'PATH': os.defpath}
        show = ['sh', '-c', 'echo $0 $A']
        with tempfile.TemporaryDirectory() as d:
            for launch, out in (((show, env, None), 'sh 1'), ((show, None, None), 'sh 0'),
                                ((['z', *show[1:]], env, '/bin/sh'), 'z 1'), ((['z', *show[1:]], None, '/bin/sh'), 'z 0'),
                                ((['ls'], env, 'ls'), 'FileNotFoundError'), ((['ls'], None, 'ls'), 'FileNotFoundError')):
                r = subprocess.run([sys.executable, '-c', code, os.path.join(BASE, 'plat'), repr(launch)], capture_output=True,
                                   text=True, timeout=20, cwd=d, env={'A': '0', 'PATH': os.defpath})
                self.assertIn(out, r.stdout if out[0] != 'F' else r.stderr, launch)


@needs(plat.SH)
class Idents(Processes):
    def test_ident_and_alive(self):
        code = 'import time; open("/proc/self/comm", "wb").write(("a" + "\\u4e2d" * 5).encode()); print(flush=True); time.sleep(30)'
        with py(code) as p:
            p.stdout.readline()      # its name is cut in the middle of a character
            x = platproc.ident(p.pid)
            self.assertIs(type(x[1]), str)
            self.assertEqual(x, (p.pid, aos_procstat.stat(p.pid)[19]))
            self.assertTrue(platproc.alive(x) and platproc.alive(list(x)))
            self.assertFalse(platproc.alive((p.pid, x[1] + '0')))
            self.assertFalse(platproc.wait_end(x, 0))
            self.assertFalse(platproc.wait_end(x, -1))
            self.assertTrue(platproc.wait_end((p.pid, x[1] + '0'), None))
            platproc.end([x])
            self.assertTrue(platproc.wait_end(x, 5))      # a zombie: ended, not reaped yet
            self.assertIsNone(platproc.ident(p.pid))
            self.assertFalse(platproc.alive(x))
            self.assertTrue(platproc.exited(p))
            self.assertIsNone(p.returncode)
            self.assertEqual((platproc.reap(p), platproc.reap(p)), (-9, -9))
            self.assertTrue(platproc.exited(p))      # reaped: no child of that number is left
            self.assertTrue(platproc.wait_end(x, 0))      # gone


# run in a child: under a low limit of descriptors, with 0 and with 1 of them free, what wait_end says of a live process
FEW = """import os, resource, sys
sys.path.insert(0, sys.argv[1])
import platproc
x = platproc.ident(int(sys.argv[2]))
platproc.wait_end(x, 0)      # what it loads is loaded
resource.setrlimit(resource.RLIMIT_NOFILE, (32, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
held = []
try:
    while True:
        held.append(os.open(os.devnull, os.O_RDONLY))
except OSError:
    pass
for free in (0, 1):
    if free:
        os.close(held.pop())
    try:
        print(free, platproc.wait_end(x, 0))
    except OSError:
        print(free, 'OSError')
"""


class Wait(unittest.TestCase):
    def test_number_of_a_thread(self):
        end = threading.Event()
        t = threading.Thread(target=end.wait, args=(30,))
        t.start()
        try:
            self.assertTrue(platproc.wait_end((t.native_id, '0'), 0))
        finally:
            end.set()
            t.join()

    @needs(plat.SH)      # the limit on descriptors is posix' own
    def test_no_free_descriptor(self):
        r = subprocess.run([sys.executable, '-c', FEW, os.path.join(BASE, 'plat'), str(os.getpid())], capture_output=True,
                           text=True, timeout=20)
        self.assertEqual((r.stdout, r.stderr), ('0 OSError\n1 OSError\n', ''))


# its child starts a process in a session of its own and ends: that one is handed to init while this one lives
HANDED = ('import subprocess, sys, time; n = subprocess.DEVNULL; '
          'c = "import subprocess; n = subprocess.DEVNULL; '
          'print(subprocess.Popen([\'sleep\', \'30\'], stdout=n, stderr=n, start_new_session=True).pid)"; '
          'print(subprocess.run([sys.executable, "-c", c], capture_output=True, text=True).stdout.strip(), flush=True); '
          'time.sleep(30)')


@needs(plat.SH)
class End(Processes):
    def test_handed_to_init_is_not_found(self):
        p = py(HANDED)
        self.addCleanup(p.stderr.close)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait, 10)
        x = platproc.ident(int(p.stdout.readline()))
        self.assertIsNotNone(x)
        self.addCleanup(platproc.end, [x])
        self.assertEqual(platproc.end(p), 0)
        self.assertEqual(platproc.reap(p), -9)
        self.assertTrue(platproc.alive(x))
        platproc.end([x])
        self.assertTrue(gone(x))

    def test_tree(self):
        p, a, b = self.family('stay')
        self.assertFalse(platproc.exited(p))
        self.assertEqual(platproc.end(p), 2)
        self.assertTrue(gone(a) and gone(b))
        self.assertEqual(platproc.reap(p), -9)
        self.assertEqual(platproc.end(p), 0)

    def test_group_only(self):
        p, a, b = self.family('stay')
        self.assertEqual(platproc.end(p, tree=False), 0)
        self.assertTrue(gone(a))
        self.assertEqual(platproc.reap(p), -9)
        self.assertTrue(platproc.alive(b))

    def test_reaped_leader(self):
        for locked in (True, False):
            p, a, b = self.family('leave')
            if locked:
                p.aos_lock = threading.Lock()
            platproc.reap(p)
            self.assertEqual(platproc.end(p), 0)
            self.assertTrue(platproc.alive(a) and platproc.alive(b))      # never the tree of a reaped one
            platproc.end(p, tree=False)
            platproc.end(p, tree=False)
            if locked:
                self.assertFalse(gone(a, 0.3))
            else:
                self.assertTrue(gone(a))
            self.assertTrue(platproc.alive(b))

    def test_idents(self):
        p, a, b = self.family('stay')
        x = platproc.ident(p.pid)
        self.assertRaises(ValueError, platproc.end, x, False)
        self.assertRaises(ValueError, platproc.end, [x], False)
        self.assertEqual(platproc.end([(p.pid, x[1] + '0')]), 0)
        self.assertTrue(platproc.alive(x) and platproc.alive(a))
        self.assertEqual(platproc.end(x), 2)
        self.assertTrue(gone(x) and gone(a) and gone(b))


# a child's program: the layer, then CODE; it says "up" once it has set what it sets
LAYER = 'import os, signal, sys, threading, time; sys.dont_write_bytecode = True; sys.path.insert(0, %r); import aos_path, platproc\n' % BASE


def asked(x):
    return platproc.ask_stop(x) is True


@needs(plat.SH)      # signals (proc_win.py has the others)
class Ask(Processes):
    def test_ident_only_that_one(self):
        p, a, b = self.family('stay')
        self.assertTrue(asked(list(platproc.ident(p.pid))))
        self.assertEqual(platproc.reap(p), -15)
        self.assertTrue(platproc.alive(a) and platproc.alive(b))

    def test_popen_the_group(self):
        p, a, b = self.family('stay')
        self.assertTrue(asked(p))
        self.assertTrue(gone(a))
        self.assertEqual(platproc.reap(p), -15)
        self.assertTrue(platproc.alive(b))

    def test_reaped_leader(self):
        p, a, b = self.family('leave')
        p.aos_lock = threading.Lock()
        platproc.reap(p)
        self.assertTrue(asked(p))      # returncode and the lock are not looked at
        self.assertTrue(gone(a))
        self.assertTrue(platproc.alive(b))

    def test_not_that_process(self):
        p, a, b = self.family('stay')
        self.addCleanup(platproc.end, p)
        self.assertRaises(ProcessLookupError, platproc.ask_stop, (a[0], a[1] + '0'))
        self.assertFalse(gone(a, 0.3))
        with py('pass') as q:
            x = platproc.ident(q.pid) or (q.pid, '0')
            self.assertTrue(platproc.wait_end(x, 5))      # a zombie
            self.assertRaises(ProcessLookupError, platproc.ask_stop, x)
        self.assertRaises(ProcessLookupError, platproc.ask_stop, x)      # reaped: gone

    def test_ignores_the_first_signal(self):
        with py('import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(flush=True); time.sleep(30)') as p:
            p.stdout.readline()
            x = platproc.ident(p.pid)
            self.assertTrue(asked(x) and asked(p))
            self.assertFalse(platproc.wait_end(x, 0.3))
            platproc.end([x])

    def test_tell_stop(self):
        p, a, b = self.family('stay')
        self.addCleanup(platproc.end, p)
        self.assertIs(aos_kill.tell_stop((a[0], a[1] + '0'), a), True)      # the first is gone, the second still told
        self.assertTrue(gone(a))
        self.assertIs(aos_kill.tell_stop(), False)
        real, seen = platproc.ask_stop, []
        try:
            for answers in ([True, False], [False, True], [False, False]):
                left = list(answers)
                platproc.ask_stop = lambda x: (seen.append(x), left.pop(0))[1]
                self.assertIs(aos_kill.tell_stop('x', 'y'), any(answers))
        finally:
            platproc.ask_stop = real
        self.assertEqual(seen, ['x', 'y'] * 3)


class Limit(unittest.TestCase):
    @needs(plat.SH)      # elsewhere fn may run in another thread
    def test_raises_in_the_main_thread(self):
        code = ('class T(BaseException): pass\n'
                'def fn():\n    print(threading.current_thread() is threading.main_thread())\n    raise T()\n'
                'try:\n    platproc.time_limit(0.1, fn); time.sleep(20)\nexcept T:\n    print("raised")\n')
        r = subprocess.run([sys.executable, '-c', LAYER + code], capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, 'True\nraised\n', ''))

    def test_stopped(self):
        code = 'x = platproc.time_limit(0.1, lambda: print("late")); x.stop(); x.stop(); time.sleep(0.4); print("done")'
        r = subprocess.run([sys.executable, '-c', LAYER + code], capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, 'done\n', ''))


class SignalName(unittest.TestCase):
    def test_signal_name(self):
        for n, name in ((9, 'SIGKILL'), (15, 'SIGTERM'), (0, ''), (-3, ''), (35, ''), (999, '')):
            self.assertEqual(platproc.signal_name(n), name)


@needs(plat.SH)      # kernlib cannot be loaded on Windows yet (fcntl)
class Terminate(unittest.TestCase):
    """kernlib's terminate with a stand-in proc: nothing is signalled."""

    def run_one(self, adopted, polls, ask=True, tell=True, late=False):
        import kernlib
        log = []

        class P:
            pid = 1

            def poll(self):
                log.append('poll')
                return polls.pop(0)

            def ask_stop(self):
                log.append('ident')
                return ask

            def wait(self, timeout=None):
                log.append(('wait', timeout))
                if late and timeout is not None:
                    raise subprocess.TimeoutExpired('x', timeout)
        p = P()
        p.adopted = adopted
        real = kernlib.L.tell_stop, kernlib.L.killtree
        kernlib.L.tell_stop = lambda x: (log.append('group'), tell)[1]
        kernlib.L.killtree = lambda x: log.append('tree')
        try:
            kernlib.Kernel.terminate(None, {'popen': p, 'grace_wait': 7})
        finally:
            kernlib.L.tell_stop, kernlib.L.killtree = real
        return log

    def test_order_and_waits(self):
        self.assertEqual(self.run_one(False, [None]), ['poll', 'group', ('wait', 7)])
        self.assertEqual(self.run_one(True, [None, None]), ['poll', 'ident', 'poll', 'group', ('wait', 7)])
        self.assertEqual(self.run_one(True, [None, 0]), ['poll', 'ident', 'poll', ('wait', 7)])
        self.assertEqual(self.run_one(True, [None, None], False, False), ['poll', 'ident', 'poll', 'group', ('wait', 0)])
        self.assertEqual(self.run_one(True, [None, None], False, True), ['poll', 'ident', 'poll', 'group', ('wait', 7)])
        self.assertEqual(self.run_one(False, [None], late=True), ['poll', 'group', ('wait', 7), 'tree', ('wait', None)])


class Caps(unittest.TestCase):
    @needs(plat.SH)
    def test_sh_runs_a_stub(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, 'lib'))
            prog = os.path.join(d, 'lib', 'p')
            with open(prog, 'w') as fh:
                fh.write('#!/bin/sh\necho "got $1"\n')
            os.chmod(prog, 0o700)
            stub = os.path.join(d, 's')
            with open(stub, 'w') as fh:
                fh.write(platproc.stub_text('$AOS_HOME/lib/p', 'program'))
            os.chmod(stub, 0o700)
            r = subprocess.run([stub, 'a b'], capture_output=True, text=True, timeout=20, env={'AOS_HOME': d, 'PATH': os.defpath})
            self.assertEqual((r.returncode, r.stdout), (0, 'got a b\n'))


if __name__ == '__main__':
    unittest.main()
