#!/usr/bin/env python3
# view_win.py: the Windows backend of the family "view": what platview says of short processes of its own, which end when their stdin does.
import os, subprocess, sys, threading, time

sys.dont_write_bytecode = True
from file import Case, only  # noqa: E402  (test/plat/file.py; it puts lib/ on the path)
import ecatmp  # noqa: E402
import plat  # noqa: E402
import platfile  # noqa: E402
import platproc  # noqa: E402
import platview  # noqa: E402

# argv: "plain", "deeper" (starts one more, says its pid) or "leaves" (the same, and ends at once); at most 20 s
CHILD = r'''
import os, subprocess, sys, threading
t = threading.Timer(20, os._exit, (1,)); t.daemon = True; t.start()
if sys.argv[1] != 'plain':
    g = subprocess.Popen([sys.executable, '-S', '-c', sys.argv[2], 'plain'], stdin=sys.stdin, stdout=subprocess.PIPE)
    g.stdout.readline()
    print(g.pid, flush=True)
    if sys.argv[1] == 'leaves': os._exit(0)
print('up', flush=True)
sys.stdin.read()
'''


class Children(Case):
    def start(self, kind='plain', *more, **kw):
        """A process of CHILD that is ready -> (Popen, the pid it said or None); its stdin is closed when the case is over."""
        p = subprocess.Popen([sys.executable, '-S', '-c', CHILD, kind, CHILD, *more], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, **kw)

        def over():
            p.stdin.close()
            p.wait(10)
            p.stdout.close()
        self.addCleanup(over)
        said = p.stdout.readline().strip()
        return p, int(said) if said.isdigit() else None


class Everywhere(Children):
    def test_the_same_on_both(self):
        p, grand = self.start('deeper')
        row = platview.row(p.pid)
        self.assertEqual(((p.pid, row.start), row.parent), (platproc.ident(p.pid), os.getpid()))
        self.assertEqual((platview.tree(p.pid), list(platview.children(p.pid))), ([platproc.ident(grand)], [grand]))
        self.assertEqual((platview.parent(grand), platview.boot_id()), (p.pid, platview.boot_id()))


@only(plat.WINDOWS)
class View(Children):
    def test_row(self):
        p, _ = self.start()
        row = platview.row(p.pid)
        self.assertEqual((p.pid, row.start), platproc.ident(p.pid))      # kernold.pid_on compares the two
        self.assertEqual((row.parent, row.zombie, row.cpu_ended), (os.getpid(), False, 0))
        self.assertTrue(row.start.isdigit() and 0 <= row.age < 20 and type(row.cpu) is int, (row.start, row.age, row.cpu))
        self.assertEqual(platview.row(str(p.pid)).start, row.start)
        self.assertEqual((platview.parent(p.pid), platview.name_of(p.pid).lower()), (os.getpid(), os.path.basename(sys.executable).lower().encode()))
        self.assertTrue(1 << 20 < platview.memory(p.pid) < 1 << 28)
        for mine in (False, True):
            self.assertIn(p.pid, platview.pids(mine))
        self.assertLess(len(platview.pids(True)), len(platview.pids()))
        self.assertTrue(platview.there(p.pid) and platview.can_measure())

    def test_cpu_is_of_now(self):
        before, until = platview.row(os.getpid()).cpu, time.process_time() + 0.05
        while time.process_time() < until:
            pass
        self.assertGreaterEqual(platview.row(os.getpid()).cpu - before, 30000)      # though the table of all is 0.1 s old at most

    def test_a_pid_that_is_none(self):
        """Windows opens process 4 for the pids 5, 6 and 7 too."""
        for pid in (os.getpid() + 1, 0, 1 << 33):
            self.assertFalse(platview.there(pid), pid)
            self.assertIsNone(platview.parent(pid))
            self.assertIsNone(platproc.ident(pid))
            for f in (platview.row, platview.memory, platview.name_of, platview.argv_text, platview.env_text, platview.children):
                self.assertRaises(OSError, f, pid)

    def test_one_of_the_system(self):
        self.assertTrue(platview.there(4))
        self.assertEqual((platview.row(4).parent, platview.name_of(4)), (0, b'System'))
        self.assertNotIn(4, platview.pids(True))
        self.assertRaises(OSError, platview.env_text, 4)
        self.assertRaises(OSError, platview.argv_text, 4)

    def test_texts(self):
        words = ['a b', '', 'q"q', 'back\\', '\u4e2d', '%PATH%']
        p, _ = self.start('plain', *words, env=dict(os.environ, a_View='x y\u4e2d'))
        text = platview.argv_text(p.pid)
        self.assertTrue(text.endswith(b'\0'))
        got = text.decode().split('\0')[:-1]
        self.assertEqual((got[1:3], got[3], got[6:]), (['-S', '-c'], CHILD, words), got)
        self.assertEqual(platview.argv_text(p.pid, 5), text[:5])
        self.assertTrue('A_VIEW=x y\u4e2d' in platview.env_text(p.pid).decode().split('\0'))      # assertIn would show all of it, secrets too
        self.assertEqual(len(platview.env_text(p.pid, 3)), 3)

    def test_the_names_it_was_started_with(self):
        """aos's programs take them out of their environment, and Windows shows only the one of now (kernold.pid_on asks for them)."""
        code = "import os, sys; os.environ.pop('AOS_X_SELF'); os.environ.update(OTHER='new', AOS_NEW='1'); print(os.getpid(), flush=True); sys.stdin.read()"
        inner = 'import subprocess, sys; subprocess.run([sys.executable, "-S", "-c", sys.argv[1]])'
        for argv, pop in (([code], True), ([inner, code], False)):
            env = dict(os.environ, AOS_X_SELF='C:\\x \u4e2d', OTHER='old')
            p = platproc.start(platproc.Launch([sys.executable, '-S', '-c', *argv], env), None, 'pipe', 'pipe', 'same')
            try:
                pid = int(p.stdout.readline())
                self.assertEqual(pid == p.pid, pop)
                got = platview.env_text(pid).decode().split('\0')      # not shown when it fails: secrets may be in it
                self.assertEqual(('AOS_X_SELF=C:\\x \u4e2d' in got, 'AOS_NEW=1' in got, 'OTHER=new' in got), (pop, not pop, True))
            finally:
                platproc.end(p)
                p.wait(5)
                p.stdin.close()
                p.stdout.close()

    def test_tree(self):
        p, grand = self.start('deeper')
        self.assertEqual(platview.tree(p.pid), [platproc.ident(grand)])
        self.assertEqual(list(platview.children(p.pid)), [grand])
        below = platview.tree(os.getpid())
        self.assertIn(platproc.ident(p.pid), below)
        self.assertIn(platproc.ident(grand), below)
        self.assertEqual(sorted(set(below)), sorted(below))
        self.assertNotIn(os.getpid(), [x[0] for x in below])

    def test_the_parent_has_ended(self):
        """Nobody takes over its children here, and the table goes on naming it: that is no parent."""
        p, grand = self.start('leaves')
        p.wait(10)
        self.assertTrue(platview.there(grand))
        self.assertEqual((platview.parent(grand), platview.row(grand).parent), (0, 0))
        self.assertEqual(platview.tree(p.pid), [])
        self.assertNotIn(grand, [x[0] for x in platview.tree(os.getpid())])

    def test_no_parent_is_younger(self):
        """A pid is given out again soon: the table names a parent that ended, and what has its pid now is another process."""
        table = plat.backend('view')._table(True)
        self.assertEqual(table[os.getpid()].parent, platview.parent(os.getpid()))
        for pid, e in table.items():
            if e.parent:
                self.assertLessEqual(table[e.parent].at, e.at, (pid, e.parent))

    def test_ended_and_still_held(self):
        p, _ = self.start()
        platview.row(p.pid)      # the table is read, with it in
        p.stdin.close()
        platproc.wait_end(platproc.ident(p.pid) or (p.pid, '0'), 10)
        for f in (platview.row, platview.memory, platview.name_of, platview.argv_text, platview.env_text, platview.children):
            self.assertRaises(OSError, f, p.pid)
        self.assertFalse(platview.there(p.pid))
        self.assertIsNone(platview.parent(p.pid))
        self.assertNotIn(p.pid, platview.pids())

    def test_many_at_once(self):
        """The table is shared by the threads of a kernel."""
        bad = []

        def ask():
            for _ in range(20):
                try:
                    if platview.row(os.getpid()).start != platproc.ident(os.getpid())[1] or os.getpid() not in platview.pids():
                        bad.append('another answer')
                except Exception as e:
                    bad.append(repr(e))
        ts = [threading.Thread(target=ask) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(20)
        self.assertEqual(bad, [])

    def test_folder_in_use(self):
        d = os.path.join(self.d, 'd')
        sub = os.path.join(d, 'sub')
        os.makedirs(sub)
        os.mkdir(d + 'x')
        with open(os.path.join(d + 'x', 'f'), 'w'):      # a neighbour whose name starts the same
            self.assertFalse(platview.folder_in_use(d))
        for at in (d, sub):
            with open(os.path.join(at, 'f'), 'w'):
                self.assertTrue(platview.folder_in_use(d), at)
            self.assertFalse(platview.folder_in_use(d), at)
        for at in (d, sub, os.path.join(sub, 'f')):      # opened as a program that lets everything be done meanwhile does
            h = plat.part('win', 'sys32').k.CreateFileW(at, 0x80000000, 7, None, 3, 0x02000000, None)
            self.assertTrue(platview.folder_in_use(d), at)
            plat.part('win', 'sys32').k.CloseHandle(h)
        self.assertFalse(platview.folder_in_use(d.upper()))
        self.assertIn('d', os.listdir(self.d))      # and not D
        for at in (d, sub):
            p, _ = self.start(cwd=at)
            self.assertTrue(platview.folder_in_use(d), at)
            self.assertTrue(os.path.isdir(at))
            p.stdin.close()
            p.wait(10)
        self.assertFalse(platview.folder_in_use(d))
        platfile.make_link(d + 'x', os.path.join(d, 'to'))
        with open(os.path.join(d + 'x', 'f'), 'w'):      # behind a link is not in it
            self.assertFalse(platview.folder_in_use(d))
        self.assertFalse(platview.folder_in_use(d + 'gone'))
        self.assertFalse(ecatmp.in_use(d))
        self.start(env=dict(os.environ, TMPDIR=d))
        self.assertTrue(ecatmp.in_use(d))
        self.assertFalse(platview.folder_in_use(d))

    def test_boot_id(self):
        self.assertTrue(platview.boot_id().isdigit())
        self.assertEqual(platview.boot_id(), platview.boot_id())


if __name__ == '__main__':
    import unittest
    unittest.main()
