#!/usr/bin/env python3
# hold.py: the held folders of plathold; a second process swaps a folder for a link while one case writes into it.
import errno, os, socket, stat, subprocess, sys, tempfile, time, unittest

sys.dont_write_bytecode = True
BASE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import plat  # noqa: E402
import platfile  # noqa: E402
import plathold  # noqa: E402

LINUX = plat.name() == plat.LINUX
LINKS = ('ld', 'lf') if not plat.why_not(plat.LINK_FILE) else ('ld',)      # Windows lets a plain user link folders only
linux = unittest.skipUnless(LINUX, 'looks at /proc, modes, FIFOs and sockets of Linux')
not_root = unittest.skipIf(not hasattr(os, 'geteuid') or os.geteuid() == 0, 'root is refused nothing by a mode')

# argv: the folder, rounds, seconds; swaps in/d (a folder) and in/link (a link to out) by rename, so many rounds, then
# ends with 0; with 1 when the seconds are over first
SWAPPER = '''import os, sys, time
os.chdir(sys.argv[1])
end = time.monotonic() + float(sys.argv[3])
def rename(old, new):
    while True:
        try:
            return os.rename(old, new)
        except PermissionError:      # Windows: somebody has a file in it open
            if sys.platform != 'win32' or time.monotonic() > end:
                raise
print('ready', flush=True)
for _ in range(int(sys.argv[2])):
    if time.monotonic() > end:
        sys.exit(1)
    rename('in/d', 'in/spare')
    rename('in/link', 'in/d')
    time.sleep(0.0001)
    rename('in/d', 'in/link')
    rename('in/spare', 'in/d')
    time.sleep(0.0001)
'''


def needs(cap):
    """The case is only for a machine that has cap (run says NOT HERE else)."""
    def mark(f):
        f.cap = cap
        return f
    return mark


class Case(unittest.TestCase):
    def setUp(self):
        if plat.why_not('held') == plat.NOT_BUILT:
            self.skipTest('the family "hold" has no backend here')
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = os.path.realpath(tmp.name)
        self.addCleanup(self.let_all)
        os.mkdir(self.at('dir'))
        self.write('dir/a', 'inside')
        self.write('f', 'text')
        platfile.make_link('dir', self.at('ld'))
        if 'lf' in LINKS:
            os.symlink('f', self.at('lf'))
        self.top = self.held(self.d)

    def let_all(self):
        for folder, names, _ in os.walk(self.d):
            for n in names:
                if not os.path.islink(os.path.join(folder, n)):
                    os.chmod(os.path.join(folder, n), 0o700)

    def at(self, name):
        return os.path.join(self.d, name)

    def write(self, name, text):
        with open(self.at(name), 'w') as f:
            f.write(text)

    def read(self, name):
        with open(self.at(name)) as f:
            return f.read()

    def held(self, *args, **kwargs):
        h = plathold.hold(*args, **kwargs)
        self.addCleanup(h.close)
        return h

    def step(self, *args, **kwargs):
        h = plathold.step(*args, **kwargs)
        self.addCleanup(h.close)
        return h

    def open(self, call, *args, **kwargs):
        f = call(*args, **kwargs)
        self.addCleanup(f.close)
        return f

    def fifo_and_sock(self):
        os.mkfifo(self.at('ff'))
        s = socket.socket(socket.AF_UNIX)
        self.addCleanup(s.close)
        here = os.getcwd()
        os.chdir(self.d)       # a socket's address has at most 107 bytes
        try:
            s.bind('s')
        finally:
            os.chdir(here)

    def refused(self, kind, number, name, call, *args, **kwargs):
        """call raises kind with that errno (and that file name, unless name is ...), and leaves nothing open."""
        before = os.listdir('/proc/self/fd') if LINUX else None
        with self.assertRaises(kind) as c:
            call(*args, **kwargs)
        self.assertEqual(c.exception.errno, number, c.exception)
        if name is not ...:
            self.assertEqual(c.exception.filename, name, c.exception)
        if LINUX:
            self.assertEqual(len(os.listdir('/proc/self/fd')), len(before), c.exception)
        return c.exception


class Hold(Case):
    def test_folder_link_file(self):
        with self.held(self.at('dir')) as h:
            self.assertEqual((h.kind, h.link), ('dir', None))
            self.assertTrue(stat.S_ISDIR(h.stat().st_mode))
        h.close()      # twice is fine
        for name in LINKS + ('f',):
            self.refused(NotADirectoryError, errno.ENOTDIR, self.at(name), plathold.hold, self.at(name))
        self.assertEqual(self.held(self.at('ld'), follow=True).kind, 'dir')
        if 'lf' in LINKS:
            self.refused(NotADirectoryError, errno.ENOTDIR, self.at('lf'), plathold.hold, self.at('lf'), follow=True)
        self.refused(FileNotFoundError, errno.ENOENT, self.at('no'), plathold.hold, self.at('no'))

    def test_any_kind(self):
        self.assertEqual(self.held(self.at('f'), any_kind=True).kind, 'file')
        for name in LINKS:
            link = self.held(self.at(name), any_kind=True)
            self.assertEqual((link.kind, link.link), ('link', platfile.read_link(self.at(name))))
        self.assertRaises(ValueError, plathold.hold, self.d, any_kind=True, read=True)

    @linux
    def test_fifo_and_socket(self):
        self.fifo_and_sock()
        self.assertEqual([self.held(self.at(n), any_kind=True).kind for n in ('ff', 's')], ['fifo', 'sock'])
        self.assertEqual([self.step(self.top, n).kind for n in ('ff', 's', 'dir', 'f')], ['fifo', 'sock', 'dir', 'file'])

    def test_of_what_is_open(self):
        first = self.held(self.at('dir'))
        fd = os.dup(first.fileno())
        self.addCleanup(os.close, fd)
        with open(self.at('f')) as f:
            self.refused(NotADirectoryError, errno.ENOTDIR, ..., plathold.hold, f)
            self.assertEqual(self.held(f, any_kind=True).kind, 'file')
            f.read()
        for given in (first, fd):
            for read in (False, True):
                second = self.held(given, read=read)
                self.assertNotEqual(second.fileno(), fd)
                self.assertFalse(os.get_inheritable(second.fileno()))
                self.assertEqual(plathold.names_in(second), ['a'])
                second.close()
                os.fstat(fd)
                self.assertEqual(first.kind, 'dir')
                first.stat()

    @linux
    @not_root
    def test_modes_of_a_folder(self):
        for mode, listed in ((0o400, True), (0o300, False)):
            os.chmod(self.at('dir'), mode)
            h = self.held(self.at('dir'))
            if listed:
                self.assertEqual(plathold.names_in(h), ['a'])
                self.assertEqual(plathold.names_in(self.held(self.at('dir'), read=True)), ['a'])
            else:
                self.refused(PermissionError, errno.EACCES, self.at('dir'), plathold.names_in, h)
                self.refused(PermissionError, errno.EACCES, self.at('dir'), plathold.hold, self.at('dir'), read=True)
                self.refused(PermissionError, errno.EACCES, 'dir', plathold.step, self.top, 'dir', read=True)
                self.refused(PermissionError, errno.EACCES, self.at('dir'), plathold.hold, h, read=True)


class Step(Case):
    def test_never_follows(self):
        for name in LINKS:
            h = self.step(self.top, name)
            self.assertEqual((h.kind, h.link), ('link', {'ld': 'dir', 'lf': 'f'}[name] if LINUX else platfile.read_link(self.at(name))))
            for how in ('folder', 'read'):
                self.refused(NotADirectoryError, errno.ENOTDIR, name, plathold.step, self.top, name, **{how: True})
        self.refused(NotADirectoryError, errno.ENOTDIR, 'f', plathold.step, self.top, 'f', folder=True)
        self.refused(FileNotFoundError, errno.ENOENT, 'no', plathold.step, self.top, 'no')

    def test_into_and_up(self):
        d = self.step(self.top, 'dir', folder=True)
        self.assertEqual(plathold.names_in(d), ['a'])
        up = self.step(d, '..')
        self.assertTrue(os.path.samestat(up.stat(), self.top.stat()))

    def test_create(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        self.assertEqual(self.step(self.top, 'new', create=True).kind, 'dir')
        self.assertEqual(self.step(self.top, 'new', create=True).kind, 'dir')
        self.assertEqual(self.step(self.top, 'f', create=True).kind, 'file')
        self.assertEqual(self.step(self.top, 'ld', create=True).kind, 'link')
        self.refused(NotADirectoryError, errno.ENOTDIR, 'f', plathold.step, self.top, 'f', create=True, folder=True)
        self.assertEqual(plathold.names_in(self.step(self.top, 'wide', create=True, mode=0o777, read=True)), [])
        if LINUX:
            self.assertEqual([stat.S_IMODE(os.stat(self.at(n)).st_mode) for n in ('new', 'wide')], [0o700, 0o755])

    def test_bad_names(self):
        d = self.step(self.top, 'dir')
        calls = (lambda n: plathold.step(d, n), lambda n: plathold.stat_in(d, n), lambda n: plathold.open_in(d, n, 'r'),
                 lambda n: plathold.remove_in(d, n), lambda n: plathold.move_in(d, n, d, 'x'),
                 lambda n: plathold.move_in(d, 'a', d, n), lambda n: plathold.link_in(d, n, 'a'))
        for i, call in enumerate(calls):
            for name in ('', '.', '..', 'a/b', '/etc', '../f'):
                if i == 0 and name == '..':
                    continue
                e = self.refused(OSError, errno.EINVAL, name, call, name)
                self.assertEqual(e.strerror, 'not one name')
        self.assertEqual(plathold.names_in(d), ['a'])
        self.assertRaises(ValueError if LINUX else OSError, plathold.step, d, 'a\0b')


class Files(Case):
    def test_stat_in(self):
        self.assertEqual(plathold.stat_in(self.top, 'f').st_size, 4)
        for name in LINKS:
            self.assertTrue(stat.S_ISLNK(plathold.stat_in(self.top, name).st_mode))
        self.refused(FileNotFoundError, errno.ENOENT, 'no', plathold.stat_in, self.top, 'no')

    def test_open_in_ways(self):
        for how, text in (('new', b'one'), ('add', b'two'), ('a', b'three'), ('rw', b'T'), ('touch', b'')):
            f = self.open(plathold.open_in, self.top, 'x', how)
            if text:
                f.write(text)
            f.close()
        self.assertEqual(self.read('x'), 'Tnetwothree')
        self.assertEqual(self.open(plathold.open_in, self.top, 'x', 'r').read(), b'Tnetwothree')
        self.open(plathold.open_in, self.top, 'x', 'w').close()
        self.assertEqual(self.read('x'), '')
        self.refused(FileExistsError, errno.EEXIST, 'x', plathold.open_in, self.top, 'x', 'new')
        self.refused(FileNotFoundError, errno.ENOENT, 'no', plathold.open_in, self.top, 'no', 'add')
        self.assertRaises(ValueError, plathold.open_in, self.top, 'x', 'z')
        for how in ('r', 'rw', 'w', 'a', 'add', 'touch'):
            self.assertRaises(ValueError, plathold.open_in, self.top, 'x', how, exact=True)

    def test_open_in_refuses(self):
        for how in ('r', 'rw', 'w', 'a', 'add', 'touch'):
            for name in LINKS if not LINUX else ('lf',):
                self.refused(OSError, errno.ELOOP, name, plathold.open_in, self.top, name, how)
        self.refused(IsADirectoryError, errno.EISDIR, 'dir', plathold.open_in, self.top, 'dir', 'r')
        self.assertEqual(self.read('f'), 'text')

    @linux
    def test_open_in_fifo_and_socket(self):
        self.fifo_and_sock()
        for how in ('r', 'a'):
            e = self.refused(OSError, errno.EINVAL, 'ff', plathold.open_in, self.top, 'ff', how)
            self.assertEqual(e.strerror, 'not a plain file')
        self.refused(OSError, errno.ENXIO, 'ff', plathold.open_in, self.top, 'ff', 'add')
        self.refused(OSError, errno.ENXIO, 's', plathold.open_in, self.top, 's', 'r')

    @linux
    def test_flags(self):
        import fcntl
        flags = lambda f: fcntl.fcntl(f, fcntl.F_GETFL)
        f = self.open(plathold.open_in, self.top, 'f', 'a')
        g = self.open(plathold.open_held, f, 'a')
        for x in (f, g):
            self.assertTrue(flags(x) & os.O_APPEND)
            self.assertFalse(flags(x) & os.O_NONBLOCK)
            self.assertFalse(os.get_inheritable(x.fileno()))

    @linux
    def test_modes(self):
        old = os.umask(0)
        self.addCleanup(os.umask, old)
        for umask, name, kwargs, mode in ((0, 'p', {'private': True}, 0o600), (0, 'm', {}, 0o666), (0o077, 'u', {'mode': 0o755}, 0o700),
                                          (0o077, 'e', {'mode': 0o755, 'exact': True}, 0o755),
                                          (0o077, 'q', {'mode': 0o755, 'exact': True, 'private': True}, 0o600)):
            os.umask(umask)
            self.open(plathold.open_in, self.top, name, 'new', **kwargs)
            self.assertEqual(stat.S_IMODE(os.stat(self.at(name)).st_mode), mode, name)

    def test_open_held_after_the_name(self):
        h = self.step(self.top, 'f')
        os.rename(self.at('f'), self.at('gone'))
        self.write('f', 'another')
        self.assertEqual(self.open(plathold.open_held, h, 'r').read(), b'text')
        os.remove(self.at('gone'))
        a = self.open(plathold.open_held, h, 'a')
        a.write(b'more')
        a.seek(0)
        self.assertEqual(a.read(), b'textmore')
        self.open(plathold.open_held, a, 'add').write(b'.')
        self.open(plathold.open_held, a, 'rw').write(b'T')
        a.seek(0)
        self.assertEqual(a.read(), b'Textmore.')
        self.assertEqual(self.read('f'), 'another')

    def test_open_held_refuses(self):
        for how in ('w', 'new', 'touch', 'z'):
            self.assertRaises(ValueError, plathold.open_held, self.top, how)
        d = self.step(self.top, 'dir')
        for how in ('r', 'rw', 'a', 'add'):
            self.refused(IsADirectoryError, errno.EISDIR, 'dir', plathold.open_held, d, how)
            for name in LINKS:
                self.refused(OSError, errno.ELOOP, name, plathold.open_held, self.step(self.top, name), how)

    @linux
    def test_open_held_fifo(self):
        self.fifo_and_sock()
        h = self.step(self.top, 'ff')
        e = self.refused(OSError, errno.EINVAL, 'ff', plathold.open_held, h, 'r')
        self.assertEqual(e.strerror, 'not a plain file')
        self.refused(OSError, errno.ENXIO, 'ff', plathold.open_held, h, 'add')
        self.refused(OSError, errno.ENXIO, 's', plathold.open_held, self.step(self.top, 's'), 'r')

    def test_names_limit(self):
        for h in (self.held(self.d), self.held(self.d, read=True)):
            every = plathold.names_in(h)
            self.assertEqual(every, os.listdir(self.d))
            self.assertEqual(plathold.names_in(h, 0), [])
            self.assertEqual(plathold.names_in(h, 2), every[:2])
            self.assertEqual(plathold.names_in(h, 99), every)
            self.assertEqual(plathold.names_in(h), every)

    def test_remove_move_link(self):
        self.assertRaises(OSError, plathold.remove_in, self.top, 'dir')
        self.refused(NotADirectoryError, errno.ENOTDIR, 'f', plathold.remove_in, self.top, 'f', folder=True)
        self.refused(NotADirectoryError, errno.ENOTDIR, 'ld', plathold.remove_in, self.top, 'ld', folder=True)
        plathold.remove_in(self.top, 'ld')
        self.assertEqual(self.read('dir/a'), 'inside')
        d = self.step(self.top, 'dir')
        plathold.move_in(self.top, 'f', d, 'b')
        self.assertEqual(self.read('dir/b'), 'text')
        if 'lf' in LINKS:
            plathold.link_in(d, 'l', '../outside/x')
            self.assertEqual(os.readlink(self.at('dir/l')), '../outside/x')
        else:
            self.assertRaises(plat.NotHere, plathold.link_in, d, 'l', '../outside/x')
            plathold.link_in(d, 'l', '..')
            self.assertEqual(platfile.read_link(self.at('dir/l')), self.d)
        self.assertRaises(FileExistsError, plathold.link_in, d, 'l', 'b')
        for n in ('l', 'a', 'b'):
            plathold.remove_in(d, n)
        plathold.remove_in(self.top, 'dir', folder=True)
        self.assertEqual(os.listdir(self.d), ['lf'] if 'lf' in LINKS else [])


class OfTheThing(Case):
    @linux
    def test_copy_mode(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        os.chmod(self.at('f'), 0o6755)
        os.utime(self.at('f'), ns=(1000, 2000))
        src = self.step(self.top, 'f')
        with self.open(plathold.open_in, self.top, 'new', 'new', private=True) as f:
            f.write(b'x')
            plathold.copy_mode(src, f)
            self.assertEqual(stat.S_IMODE(os.fstat(f.fileno()).st_mode), 0o6755)
            self.assertNotEqual(os.stat(self.at('new')).st_mtime_ns, 2000)
            plathold.copy_mode(src, f.fileno(), times=True)
        st = os.stat(self.at('new'))
        self.assertEqual((st.st_atime_ns, st.st_mtime_ns), (1000, 2000))
        d = self.step(self.top, 'dir')
        plathold.copy_mode(src, d, times=True)
        st = d.stat()
        self.assertEqual((stat.S_IMODE(st.st_mode), st.st_mtime_ns), (0o6755, 2000))
        self.refused(OSError, errno.EOPNOTSUPP, 'lf', plathold.copy_mode, src, self.step(self.top, 'lf'))
        self.assertEqual(stat.S_IMODE(os.stat(self.at('f')).st_mode), 0o6755)

    @linux
    def test_copy_mode_from_a_link(self):
        link = self.step(self.top, 'lf')
        d = self.step(self.top, 'dir')
        with self.open(plathold.open_in, self.top, 'new', 'new', private=True) as f:
            for dst, mode in ((f, 0o600), (f.fileno(), 0o600), (d, stat.S_IMODE(d.stat().st_mode))):
                e = self.refused(OSError, errno.ELOOP, 'lf', plathold.copy_mode, link, dst, times=True)
                self.assertEqual(e.strerror, os.strerror(errno.ELOOP))
                now = dst.stat() if dst is d else os.fstat(f.fileno())
                self.assertEqual(stat.S_IMODE(now.st_mode), mode)

    @linux
    def test_let_me_in(self):
        for before, after in ((0o400, 0o700), (0o055, 0o755), (0o750, 0o750), (0o1000, 0o1700)):
            os.chmod(self.at('dir'), before)
            h = self.step(self.top, 'dir')
            h.let_me_in()
            self.assertEqual(stat.S_IMODE(h.stat().st_mode), after)
        link = self.step(self.top, 'lf')
        link.let_me_in()

    @linux
    def test_owner_and_mine(self):
        h = self.step(self.top, 'f')
        self.assertEqual(h.stat().st_uid, os.getuid())
        self.assertTrue(platfile.mine(h))
        os.chmod(self.at('f'), 0o644)
        self.assertEqual(platfile.private_why(h, strict=True), 'mode 644')
        self.refused(OSError, errno.EBADF, ..., platfile.make_private, h)

    @linux
    def test_real_and_path_of(self):
        h = self.step(self.top, 'dir')
        os.rename(self.at('dir'), self.at('moved'))
        self.assertEqual(plathold.real(h), self.at('moved'))
        self.assertEqual(plathold.real(h.fileno()), self.at('moved'))
        self.assertEqual(os.listdir(plathold.path_of(h)), ['a'])
        out = subprocess.run([sys.executable, '-c', 'import os, sys; print(os.listdir(sys.argv[1]))', plathold.path_of(h)],
                             pass_fds=(h.fileno(),), capture_output=True, text=True, timeout=20)
        self.assertEqual(out.stdout, "['a']\n", out.stderr)

    @needs('held')
    def test_mount(self):
        self.assertEqual(self.step(self.top, 'dir').mount(), self.top.mount())
        if LINUX:
            self.assertNotEqual(self.held('/proc').mount(), self.held('/').mount())

    def test_after_close(self):
        other = self.held(self.d)
        for end in ('close', 'detach'):
            h = self.held(self.at('dir'))
            kind = h.kind
            fd = h.detach() if end == 'detach' else h.close()
            if fd is not None:
                os.close(fd)
            h.close()
            self.assertEqual(h.kind, kind)
            calls = (h.fileno, h.detach, h.stat, h.mount, h.let_me_in, h.__enter__, lambda: plathold.hold(h),
                     lambda: plathold.step(h, 'a'), lambda: plathold.stat_in(h, 'a'), lambda: plathold.open_in(h, 'a', 'r'),
                     lambda: plathold.open_held(h, 'r'), lambda: plathold.names_in(h), lambda: plathold.remove_in(h, 'a'),
                     lambda: plathold.move_in(h, 'a', other, 'a'), lambda: plathold.move_in(other, 'f', h, 'f'),
                     lambda: plathold.link_in(h, 'z', 'a'), lambda: plathold.copy_mode(h, other),
                     lambda: plathold.copy_mode(other, h), lambda: plathold.real(h), lambda: plathold.path_of(h))
            for call in calls:
                self.refused(OSError, errno.EBADF, None, call)
        self.assertEqual(self.read('dir/a'), 'inside')
        self.assertEqual(self.read('f'), 'text')


class Swap(Case):
    @needs('held')
    def test_a_folder_swapped_for_a_link(self):
        for n in ('in', 'in/d', 'out'):
            os.mkdir(self.at(n))
        platfile.make_link(self.at('out'), self.at('in/link'))
        inside = self.held(self.at('in'))
        p = subprocess.Popen([sys.executable, '-c', SWAPPER, self.d, '1000' if LINUX else '200', '30'], stdout=subprocess.PIPE, text=True)

        def end():
            p.kill()
            p.wait()
            p.stdout.close()
        self.addCleanup(end)
        self.assertEqual(p.stdout.readline(), 'ready\n')
        wrote = refused = tries = 0
        until = time.monotonic() + 30
        while p.poll() is None and time.monotonic() < until:
            tries += 1
            try:
                with plathold.step(inside, 'd', folder=True) as d:
                    with plathold.open_in(d, 'w%d' % tries, 'new') as f:
                        f.write(b'x')
                    wrote += 1
            except NotADirectoryError:
                refused += 1
            except FileNotFoundError:
                pass      # between the two renames
        self.assertEqual(p.poll(), 0, 'the swapping process did not do its rounds')
        self.assertEqual(len(os.listdir(self.at('out'))), 0, 'something was written outside the held folder')
        self.assertTrue(wrote and refused, 'nothing was tested: %d writes, %d refusals in %d tries' % (wrote, refused, tries))


if __name__ == '__main__':
    unittest.main()
