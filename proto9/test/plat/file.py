#!/usr/bin/env python3
# file.py: replace, remove, lock, links and rights of platfile; a second process holds or is started while the lock is held.
import errno, os, subprocess, sys, tempfile, threading, time, unittest

sys.dont_write_bytecode = True
BASE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import plat  # noqa: E402
import platfile  # noqa: E402

PLAT = os.path.join(os.path.realpath(BASE), 'plat')
# argv: the folder of platfile, the file, shared 0|1; prints "held", keeps the lock until its stdin ends or it is killed
HOLDER = '''import sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import platfile
lock = platfile.lock(sys.argv[2], shared=sys.argv[3] == '1')
print('held', flush=True)
sys.stdin.read()
'''


def needs(cap):
    """The case is only for a machine that has cap (run says NOT HERE else)."""
    def mark(f):
        f.cap = cap
        return f
    return mark


def only(rules):
    """The class is there only where these path rules hold; elsewhere its place is taken by another one."""
    return lambda c: c if plat.rules() == rules else None


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.path = os.path.join(self.d, 'lock')

    def write(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, 'w') as fh:
            fh.write(text)
        return p

    def read(self, p):
        with open(p) as fh:
            return fh.read()

    def holder(self, shared=False):
        p = subprocess.Popen([sys.executable, '-c', HOLDER, PLAT, self.path, '1' if shared else '0'],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.end, p)
        self.assertEqual(p.stdout.readline(), 'held\n')
        return p

    @staticmethod
    def end(p):
        p.kill()
        p.wait()
        p.stdin.close()
        p.stdout.close()

    def free(self, shared=False):
        """True when a lock of this kind can be had now; it is let go again."""
        got = platfile.lock(self.path, shared=shared, wait=False)
        if got is None:
            return False
        got.release()
        return True


class Replace(Case):
    def held(self, path):
        """A program that has path open the plain way; at a line of its stdin it prints what it reads there and ends."""
        p = subprocess.Popen([sys.executable, '-c', 'import sys\nf = open(sys.argv[1])\nprint(flush=True)\nsys.stdin.readline()\nprint(f.read())', path],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.end, p)
        p.stdout.readline()
        return p

    def test_over_a_file_held_open(self):
        new, old = self.write('new', 'two'), self.write('old', 'one')
        p = self.held(old)
        if plat.rules() == plat.WINDOWS:
            t = time.monotonic()
            self.assertRaises(PermissionError, platfile.replace, new, old)
            self.assertRaises(PermissionError, platfile.remove, old)
            self.assertGreater(time.monotonic() - t, 3.9)
            self.assertEqual((self.read(old), self.read(new)), ('one', 'two'))
            threading.Timer(0.3, p.communicate, ('\n',)).start()      # it lets go meanwhile
            platfile.replace(new, old)
        else:
            platfile.replace(new, old)
            self.assertEqual(p.communicate('\n')[0], 'one\n')
        self.assertEqual((self.read(old), os.path.exists(new)), ('two', False))

    def test_over_a_file_that_is_locked(self):
        new, old = self.write('new', 'two'), self.write('old', 'one')
        t = time.monotonic()
        with platfile.lock(old):
            self.assertEqual(self.read(old), 'one')      # a lock keeps no reader out
            platfile.replace(new, old)
            platfile.remove(old)
        self.assertLess(time.monotonic() - t, 1)      # what the layer opens stands in nobody's way
        self.assertFalse(os.path.lexists(old))

    def test_read_only(self):
        new, old = self.write('new', 'two'), self.write('old', 'one')
        os.chmod(old, 0o400)
        os.chmod(new, 0o400)
        platfile.replace(new, old)
        self.assertEqual(self.read(old), 'two')
        platfile.remove(old)
        self.assertFalse(os.path.lexists(old))

    def test_folders(self):
        p, folder = self.write('a', 'one'), os.path.join(self.d, 'folder')
        os.mkdir(folder)
        self.assertRaises(IsADirectoryError, platfile.replace, p, folder)
        self.assertRaises(NotADirectoryError, platfile.replace, folder, p)
        self.assertEqual((self.read(p), os.path.isdir(folder)), ('one', True))
        self.assertRaises(IsADirectoryError, platfile.remove, folder)

    def test_missing_leaves_the_old_one(self):
        old = self.write('old', 'one')
        self.assertRaises(FileNotFoundError, platfile.replace, os.path.join(self.d, 'none'), old)
        self.assertEqual(self.read(old), 'one')

    def test_remove(self):
        p = self.write('a', '')
        platfile.remove(p)
        self.assertFalse(os.path.lexists(p))
        self.assertRaises(FileNotFoundError, platfile.remove, p)


class Lock(Case):
    def test_exclusive(self):
        p = self.holder()
        self.assertEqual((self.free(), self.free(shared=True)), (False, False))
        self.end(p)      # killed: the lock is gone with it
        self.assertTrue(self.free())

    def test_shared(self):
        self.holder(shared=True)
        self.assertEqual((self.free(shared=True), self.free()), (True, False))

    def test_waits(self):
        p = self.holder()
        q = subprocess.Popen([sys.executable, '-c', HOLDER, PLAT, self.path, '0'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.end, q)
        time.sleep(0.3)
        self.assertIsNone(q.poll())
        p.stdin.close()
        p.wait()
        self.assertEqual(q.stdout.readline(), 'held\n')

    def test_made_with_mode_and_never_emptied(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        with platfile.lock(self.path):
            pass
        other = os.path.join(self.d, 'wide')
        platfile.lock(other, mode=0o666).release()
        if plat.rules() == plat.UNIX:
            self.assertEqual((os.stat(self.path).st_mode & 0o777, os.stat(other).st_mode & 0o777), (0o600, 0o644))
        kept = self.write('text', 'kept')
        platfile.lock(kept).release()
        self.assertEqual(self.read(kept), 'kept')

    def test_release_twice_and_dropped(self):
        a = platfile.lock(self.path)
        a.release()
        a.release()
        fd = os.open(self.path, os.O_RDWR)
        self.addCleanup(os.close, fd)
        platfile.lock(fd)      # not kept: the lock stays as long as fd is open
        self.assertFalse(self.free())

    def test_given_descriptor_and_file_stay_open(self):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        got = platfile.lock(fd)
        self.assertFalse(self.free())
        got.release()
        os.fstat(fd)
        self.assertTrue(self.free())
        with open(self.path, 'a+') as fh:
            with platfile.lock(fh):
                self.assertFalse(self.free())
            self.assertFalse(fh.closed)

    def test_a_started_program_does_not_keep_it(self):
        got = platfile.lock(self.path)
        p = subprocess.Popen([sys.executable, '-c', 'import sys; sys.stdin.read()'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             close_fds=False, text=True)
        self.addCleanup(self.end, p)
        fd = got._fd
        self.assertFalse(os.get_inheritable(fd))
        os.close(fd)      # as when this process ends: no LOCK_UN, only its own descriptor goes
        self.assertTrue(self.free())

    @needs(plat.LINK_FILE)
    def test_links(self):
        target = self.write('target', '')
        os.symlink(target, self.path)
        with self.assertRaises(OSError) as c:
            platfile.lock(self.path, follow=False)
        self.assertEqual(c.exception.errno, errno.ELOOP)
        with platfile.lock(self.path):
            self.assertIsNone(platfile.lock(target, wait=False))

    def test_cannot_be_opened(self):
        before = len(os.listdir('/proc/self/fd')) if os.path.isdir('/proc/self/fd') else None
        self.assertRaises(IsADirectoryError, platfile.lock, self.d, wait=False)
        self.assertRaises(FileNotFoundError, platfile.lock, os.path.join(self.d, 'no', 'lock'))
        self.holder()
        self.assertIsNone(platfile.lock(self.path, wait=False))
        if before is not None:      # nothing that lock opened is left (two pipes of the holder are)
            self.assertEqual(len(os.listdir('/proc/self/fd')), before + 2)


class Links(Case):
    @needs(plat.LINK_FILE)
    def test_make_and_read(self):
        platfile.make_link('not there', self.path)
        self.assertEqual((platfile.read_link(self.path), platfile.is_link(self.path)), ('not there', True))
        self.assertRaises(FileExistsError, platfile.make_link, 'x', self.path)
        self.assertEqual(platfile.read_link(os.fsencode(self.path)), b'not there')

    def test_no_link(self):
        p = self.write('a', '')
        self.assertEqual((platfile.read_link(p), platfile.read_link(self.d)), (None, None))
        self.assertEqual((platfile.is_link(p), platfile.is_link(self.d), platfile.is_link(self.path)), (False, False, False))
        self.assertRaises(FileNotFoundError, platfile.read_link, self.path)
        self.assertRaises(NotADirectoryError if plat.rules() == plat.UNIX else FileNotFoundError, platfile.read_link, os.path.join(p, 'x'))
        self.assertRaises(ValueError, platfile.read_link, 'a\0b')
        self.assertFalse(platfile.is_link('a\0b'))

    @needs(plat.LINK_FILE)
    def test_removing_leaves_the_target(self):
        p = self.write('a', 'kept')
        platfile.make_link(p, self.path)
        platfile.remove(self.path)
        self.assertEqual((os.path.lexists(self.path), self.read(p)), (False, 'kept'))


    @needs(plat.LINK_DIR)
    def test_to_a_folder(self):
        folder = os.path.join(self.d, 'folder')
        os.mkdir(folder)
        inside = self.write(os.path.join('folder', 'a'), 'kept')
        platfile.make_link(folder, self.path)
        self.assertEqual((platfile.read_link(self.path), platfile.is_link(self.path)), (folder, True))
        self.assertEqual(platfile.read_link(os.fsencode(self.path)), os.fsencode(folder))
        self.assertRaises(FileExistsError, platfile.make_link, folder, self.path)
        platfile.make_link('folder', os.path.join(self.d, 'near'))      # from the link's own folder, not from the cwd
        self.assertTrue(os.path.samefile(os.path.join(self.d, 'near', 'a'), inside))
        with self.assertRaises(OSError) as c:
            platfile.make_private(self.path)
        self.assertEqual(c.exception.errno, errno.ELOOP)
        platfile.remove(self.path)
        self.assertEqual((os.path.lexists(self.path), self.read(inside)), (False, 'kept'))

    def test_what_cannot_be_made_says_so(self):
        why = plat.why_not(plat.LINK_FILE)
        if why:
            with self.assertRaises(plat.NotHere) as c:
                platfile.make_link(self.write('a', ''), self.path)
            self.assertEqual((c.exception.cap, c.exception.why, os.path.lexists(self.path)), (plat.LINK_FILE, why, False))


@only(plat.UNIX)
class Rights(Case):
    def made(self, mode, name='f'):
        p = self.write(name, '')
        os.chmod(p, mode)
        return p

    @staticmethod
    def mode(p):
        return os.lstat(p).st_mode & 0o7777

    def test_make_private_by_path(self):
        p = self.made(0o644)
        platfile.make_private(p)
        folder = os.path.join(self.d, 'folder')
        os.mkdir(folder)
        os.chmod(folder, 0o2755)
        platfile.make_private(folder)
        self.assertEqual((self.mode(p), self.mode(folder)), (0o600, 0o700))
        before = os.lstat(p).st_ctime_ns
        time.sleep(0.02)
        platfile.make_private(p)
        self.assertEqual(os.lstat(p).st_ctime_ns, before)
        self.assertRaises(FileNotFoundError, platfile.make_private, self.path)

    def test_make_private_refuses_a_link(self):
        p = self.made(0o644)
        os.symlink(p, self.path)
        with self.assertRaises(OSError) as c:
            platfile.make_private(self.path)
        self.assertEqual((c.exception.errno, self.mode(p)), (errno.ELOOP, 0o644))

    def test_make_private_open(self):
        p = self.made(0o400)
        with open(p) as fh:
            platfile.make_private(fh)
            self.assertEqual(self.mode(p), 0o600)
            os.chmod(p, 0o644)
            platfile.make_private(fh.fileno())
        self.assertEqual(self.mode(p), 0o600)

    def test_private_why(self):
        for mode, plain, strict in ((0o600, '', ''), (0o644, '', 'mode 644'), (0o620, 'mode 620', 'mode 620'),
                                    (0o602, 'mode 602', 'mode 602'), (0o400, '', '')):
            p = self.made(mode, 'm%o' % mode)
            with open(p) as fh:
                for target in (p, fh, fh.fileno()):
                    self.assertEqual((platfile.private_why(target), platfile.private_why(target, strict=True, owner=False)),
                                     (plain, strict), (mode, target))
        self.assertRaises(FileNotFoundError, platfile.private_why, self.path)

    def test_private_why_of_a_link(self):
        os.symlink(self.made(0o600), self.path)
        self.assertEqual((platfile.private_why(self.path, strict=True), platfile.private_why(self.path, strict=True, follow=True)),
                         ('mode 777', ''))

    def test_owner(self):
        p = self.made(0o600)
        self.assertEqual((platfile.mine(p), platfile.user_tag()), (True, str(os.getuid())))
        with open(p) as fh:
            self.assertTrue(platfile.mine(fh) and platfile.mine(fh.fileno()))
        self.assertRaises(FileNotFoundError, platfile.mine, self.path)
        other = '/etc/passwd'
        uid = os.lstat(other).st_uid
        if uid != os.getuid():
            self.assertFalse(platfile.mine(other))
            self.assertEqual(platfile.private_why(other), 'owner uid %d' % uid)
            self.assertEqual(platfile.private_why(other, owner=False), '')


@only(plat.WINDOWS)
class RightsByList(Case):
    """Everyone is S-1-1-0; icacls, a program of Windows, gives it rights."""

    def give(self, p, rights):
        subprocess.run(['icacls', p, '/grant', '*S-1-1-0:' + rights], check=True, stdout=subprocess.DEVNULL)

    def whys(self, target):
        return platfile.private_why(target), platfile.private_why(target, strict=True)

    def test_a_file(self):
        p = self.write('f', 'x')
        with open(p) as fh:
            for target in (p, fh, fh.fileno()):
                platfile.make_private(target)
                self.assertEqual(self.whys(target), ('', ''))
                self.give(p, '(R)')
                self.assertEqual(self.whys(target), ('', 'rights for Everyone'))
                self.give(p, '(W)')
                self.assertEqual(self.whys(target), ('rights for Everyone',) * 2)
        platfile.make_private(p)
        self.assertEqual((self.whys(p), self.read(p)), (('', ''), 'x'))
        self.assertRaises(FileNotFoundError, platfile.make_private, self.path)
        self.assertRaises(FileNotFoundError, platfile.private_why, self.path)

    def test_a_new_lock_file(self):
        self.give(self.d, '(OI)(CI)(R)')
        wide = os.path.join(self.d, 'wide')
        platfile.lock(self.path).release()
        platfile.lock(wide, mode=0o666).release()
        self.assertEqual((self.whys(self.path)[1], self.whys(wide)[1]), ('', 'rights for Everyone'))

    def test_a_read_only_file_can_be_written_again(self):
        p = self.write('f', '')
        os.chmod(p, 0o400)
        with open(p) as fh:
            platfile.make_private(fh)
        self.assertEqual(self.read(self.write('f', 'x')), 'x')

    def test_a_folder(self):
        folder = os.path.join(self.d, 'folder')
        os.mkdir(folder)
        self.give(folder, '(OI)(CI)(M)')
        before = self.write(os.path.join('folder', 'a'), '')
        self.assertEqual(self.whys(before), ('rights for Everyone',) * 2)
        platfile.make_private(folder)
        after = self.write(os.path.join('folder', 'b'), '')
        self.assertEqual([self.whys(p) for p in (folder, before, after)], [('', '')] * 3)

    def test_a_link(self):
        folder = os.path.join(self.d, 'folder')
        os.mkdir(folder)
        platfile.make_private(folder)
        platfile.make_link(folder, self.path)
        self.give(folder, '(R)')
        self.assertEqual(platfile.private_why(self.path, strict=True, follow=True), 'rights for Everyone')
        self.assertTrue(platfile.mine(self.path))

    def test_owner(self):
        p = self.write('f', '')
        with open(p) as fh:
            self.assertTrue(platfile.mine(p) and platfile.mine(fh) and platfile.mine(fh.fileno()))
        self.assertRaises(FileNotFoundError, platfile.mine, self.path)
        self.assertRegex(platfile.user_tag(), r'^S-1-[0-9-]+$')
        other = os.path.join(os.environ['SystemRoot'], 'explorer.exe')
        self.assertFalse(platfile.mine(other))
        self.assertRegex(platfile.private_why(other), '^owner S-1-')
        self.assertEqual(platfile.private_why(other, owner=False).startswith('owner'), False)
        self.assertRaises(PermissionError, platfile.make_private, other)


if __name__ == '__main__':
    unittest.main()
