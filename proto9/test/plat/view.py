#!/usr/bin/env python3
# view.py: platview answers as the reads of /proc it stands for, on short processes of its own that end when their stdin does.
import errno, os, select, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock

sys.dont_write_bytecode = True
BASE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import ecatmp  # noqa: E402
import plat  # noqa: E402
import platproc  # noqa: E402
import platview  # noqa: E402

# argv: a file to make when ready, then "deeper" (start a grandchild in a session of its own) or "cut" (a name cut inside a
# character) or "plain"; it then waits until its stdin ends, at most 30 s
CHILD = r'''
import os, select, subprocess, sys
ready, kind, code = sys.argv[1:4]
if kind == 'cut':
    with open('/proc/self/comm', 'wb') as fh: fh.write(('a' + '\u4e2d' * 5).encode())
if kind == 'deeper':
    g = subprocess.Popen([sys.executable, '-c', code, ready + '.g', 'plain', code], start_new_session=True)
    with open(ready + '.pid', 'w') as fh: fh.write(str(g.pid))
open(ready, 'w').close()
select.select([sys.stdin], [], [], 30)
if kind == 'deeper': g.wait(timeout=30)
'''


def needs(cap):
    """The case is only for a machine that has cap (run says NOT HERE else)."""
    def mark(f):
        f.cap = cap
        return f
    return mark


def wait_for(what):
    end = time.monotonic() + 20
    while not what():
        if time.monotonic() > end:
            raise AssertionError('not in time')
        time.sleep(0.01)


class Processes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)

    def start(self, kind, **env):
        """A process of CHILD, ready; it is ended (by closing its stdin) and reaped when the case is over."""
        ready = os.path.join(self.tmp, 'ready%d' % len(os.listdir(self.tmp)))
        p = subprocess.Popen([sys.executable, '-c', CHILD, ready, kind, CHILD], stdin=subprocess.PIPE, env=dict(os.environ, **env))

        def over():
            p.stdin.close()
            p.wait(timeout=20)
        self.addCleanup(over)
        wait_for(lambda: os.path.exists(ready) and (kind != 'deeper' or os.path.exists(ready + '.g')))
        p.ready = ready
        return p


@unittest.skipUnless(os.path.isdir('/proc/self'), 'it compares with /proc; for Windows there is view_win.py')
class Seen(Processes):
    @needs(plat.PROC_ENV)
    def test_row_and_ident(self):
        p = self.start('cut')
        row = platview.row(p.pid)
        self.assertEqual(row.start, platproc.ident(p.pid)[1])      # kernold.pid_on compares the two
        self.assertIs(type(row.start), str)
        self.assertTrue(row.start.isdigit())
        self.assertEqual((row.parent, row.zombie), (os.getpid(), False))
        self.assertTrue(0 <= row.age < 60)
        self.assertIs(type(row.cpu), int)
        self.assertEqual(platview.row(str(p.pid)).start, row.start)
        self.assertEqual(platview.name_of(p.pid), ('a' + '\u4e2d' * 5).encode()[:15])
        self.assertEqual(platview.parent(p.pid), os.getpid())
        self.assertGreater(platview.memory(p.pid), 0)
        self.assertIn(p.pid, platview.pids())
        self.assertIn(p.pid, platview.pids(mine=True))
        self.assertTrue(platview.there(p.pid) and platview.can_measure())

    @needs(plat.PROC_ENV)
    def test_texts(self):
        p = self.start('plain', A_VIEW='x y')
        with open(f'/proc/{p.pid}/cmdline', 'rb') as fh:
            line = fh.read()
        self.assertEqual(platview.argv_text(p.pid), line)
        self.assertEqual(platview.argv_text(p.pid, 5), line[:5])
        self.assertTrue(line.endswith(b'\0'))
        self.assertTrue(b'A_VIEW=x y' in platview.env_text(p.pid).split(b'\0'))      # assertIn would show all of it, secrets too
        self.assertEqual(len(platview.env_text(p.pid, 3)), 3)

    @needs(plat.PROC_ENV)
    def test_tree(self):
        p = self.start('deeper')
        with open(p.ready + '.pid') as fh:
            grand = int(fh.read())
        self.assertNotEqual(os.getsid(grand), os.getsid(p.pid))
        below = platview.tree(os.getpid())
        self.assertEqual(sorted(below), sorted(plat.backend('proc').below(os.getpid())))
        self.assertIn(platproc.ident(grand), below)
        self.assertEqual([x[0] for x in platview.tree(p.pid)], [grand])
        self.assertIn(p.pid, list(platview.children(os.getpid())))
        self.assertEqual(list(platview.children(p.pid)), [grand])

    @needs(plat.PROC_ENV)
    def test_zombie_and_gone(self):
        p = subprocess.Popen([sys.executable, '-c', 'pass'])
        self.addCleanup(p.wait, 20)
        wait_for(lambda: platview.row(p.pid).zombie)
        self.assertIn(p.pid, platview.pids())
        self.assertTrue(platview.there(p.pid))
        self.assertEqual(platview.parent(p.pid), os.getpid())
        self.assertNotIn(p.pid, [x[0] for x in platview.tree(os.getpid())])
        self.assertEqual(platview.argv_text(p.pid), b'')
        p.wait(timeout=20)
        for f in (platview.row, platview.memory, platview.name_of, platview.argv_text, platview.env_text,
                  lambda pid: list(platview.children(pid))):
            self.assertRaises(OSError, f, p.pid)
        self.assertFalse(platview.there(p.pid))
        self.assertIsNone(platview.parent(p.pid))

    @needs(plat.PROC_ENV)
    def test_cpu_of_a_reaped_child(self):
        before = platview.row(os.getpid())
        p = subprocess.Popen([sys.executable, '-c', 'import time\nwhile time.process_time() < 0.3: pass'])
        p.wait(timeout=30)
        after = platview.row(os.getpid())
        self.assertGreaterEqual(after.cpu_ended - before.cpu_ended, 200000)
        self.assertGreaterEqual(after.cpu - before.cpu, after.cpu_ended - before.cpu_ended)
        self.assertEqual(after.cpu_ended % (1000000 // os.sysconf('SC_CLK_TCK')), 0)

    @needs(plat.PROC_ENV)
    def test_children_of_a_thread_that_ended(self):
        p = self.start('deeper')
        real = os.listdir
        with mock.patch.object(os, 'listdir', lambda d: real(d) + ['0'] if str(d).endswith('/task') else real(d)):
            given = []
            with self.assertRaises(OSError):
                for c in platview.children(p.pid):
                    given.append(c)
        self.assertEqual(given, list(platview.children(p.pid)))
        self.assertTrue(given)

    @needs(plat.PROC_ENV)
    def test_folder_in_use(self):
        d = os.path.join(self.tmp, 'd')
        os.mkdir(d)
        os.mkdir(d + 'x')
        self.assertFalse(platview.folder_in_use(d))
        self.assertFalse(ecatmp.in_use(d))
        with open(os.path.join(d + 'x', 'f'), 'w'):      # a neighbour whose name starts the same
            self.assertFalse(platview.folder_in_use(d))
        with open(os.path.join(d, 'f'), 'w'):
            self.assertTrue(platview.folder_in_use(d) and ecatmp.in_use(d))
        was = os.getcwd()
        os.chdir(d)
        try:
            self.assertTrue(platview.folder_in_use(d) and ecatmp.in_use(d))
        finally:
            os.chdir(was)
        self.start('plain', TMPDIR=d + '/')
        self.assertTrue(ecatmp.in_use(d))
        self.assertFalse(platview.folder_in_use(d))
        shutil.rmtree(d + 'x')

    @needs(plat.PROC_ENV)
    def test_nothing_listed(self):
        def no(d):
            raise PermissionError(d)
        with mock.patch.object(os, 'listdir', no):
            self.assertRaises(OSError, platview.pids)
            self.assertEqual(platview.tree(os.getpid()), [])
            self.assertTrue(platview.folder_in_use(self.tmp))
            self.assertTrue(ecatmp.in_use(self.tmp))

    @needs(plat.PROC_ENV)
    def test_boot_id(self):
        with open('/proc/sys/kernel/random/boot_id') as fh:
            self.assertEqual(platview.boot_id(), fh.read().strip())


class NoView(unittest.TestCase):
    def test_what_never_raises(self):
        with mock.patch.object(sys, 'platform', 'darwin'):      # no row: the none backend
            said = (platview.can_measure(), platview.there(1), platview.parent(1), platview.boot_id(), platview.tree(1))
            self.assertEqual(said, (False, False, None, None, []))
            for f in (platview.pids, lambda: platview.row(1), lambda: platview.env_text(1), lambda: platview.folder_in_use('/')):
                self.assertRaises(plat.NotHere, f)
            self.assertTrue(ecatmp.in_use('/nowhere'))

    def test_a_backend_that_does_not_load(self):
        for why, answers in ((OSError(errno.EMFILE, 'no free descriptor'), (True, [], None, True, None)),
                             (ImportError('no such library'), (False, [], None, False, None))):
            with mock.patch.object(plat, 'backend', side_effect=why):
                said = (platview.can_measure(), platview.tree(1), platview.parent(1), platview.there(1), platview.boot_id())
                self.assertEqual(said, answers)


if __name__ == '__main__':
    unittest.main()
