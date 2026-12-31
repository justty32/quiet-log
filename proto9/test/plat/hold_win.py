#!/usr/bin/env python3
# hold_win.py: the Windows backend of the family "hold": a held folder stays the one that was opened, whatever is done to its name.
import errno, os, stat, subprocess, sys, threading, time, unittest

sys.dont_write_bytecode = True
from file import Case, only  # noqa: E402  (test/plat/file.py; it puts lib/ on the path)
import plat  # noqa: E402
import plathold as H  # noqa: E402
import platfile  # noqa: E402

# argv: a folder and one to lead to; swaps the folder for a junction to the other and back until its stdin ends, at most 20 s
SWAPPER = r'''
import _winapi, os, sys, threading, time
at, other = sys.argv[1:]; done = []
threading.Thread(target=lambda: (sys.stdin.read(), done.append(1)), daemon=True).start()
print('up', flush=True); n = 0; end = time.time() + 20
while not done and time.time() < end:
    try:
        os.rename(at, at + '-old'); _winapi.CreateJunction(other, at); time.sleep(0); os.rmdir(at); os.rename(at + '-old', at); n += 1
    except OSError:
        if not os.path.lexists(at) and os.path.lexists(at + '-old'): os.rename(at + '-old', at)
if os.path.lexists(at + '-old'):
    if os.path.lexists(at): os.rmdir(at)
    os.rename(at + '-old', at)
print(n)
'''


class Hold(Case):
    def setUp(self):
        super().setUp()
        self.x, self.y = os.path.join(self.d, 'x'), os.path.join(self.d, 'y')
        os.makedirs(os.path.join(self.x, 'sub'))
        os.mkdir(self.y)
        self.write(r'x\f', 'mine')

    def held(self, *a, **kw):
        h = H.hold(*a, **kw)
        self.addCleanup(h.close)
        return h

    def step(self, *a, **kw):
        h = H.step(*a, **kw)
        self.addCleanup(h.close)
        return h

    def said(self, number, name, do, *a, **kw):
        with self.assertRaises(OSError) as got:
            do(*a, **kw)
        self.assertEqual((got.exception.errno, got.exception.filename), (number, name))

    def junction(self, to, at):
        import _winapi
        try:
            _winapi.CreateJunction(to, at)
        except PermissionError:
            self.skipTest('a box makes no junction')
        return at

    def text(self, f):
        with f:
            return f.read()


class Everywhere(Case):
    def test_a_pointer_file_is_a_file(self):
        with H.hold(self.write('p', 'tcp 127.0.0.1:5000 abc'), any_kind=True) as h:
            self.assertEqual(h.kind, 'file')


@only(plat.WINDOWS)
class Swapped(Hold):
    def swap(self):
        """The folder x is held, then renamed, and another put in its place."""
        h = self.held(self.x)
        os.rename(self.x, self.x + '-old')
        os.mkdir(self.x)
        self.write(r'x\f', 'the other')
        return h

    def test_all_reach_the_old_one(self):
        h, y = self.swap(), self.held(self.y)
        self.assertEqual(self.text(H.open_in(h, 'f', 'r')), b'mine')
        with H.open_in(h, 'new', 'new') as f:
            f.write(b'n')
        self.step(h, 'made', create=True)
        self.assertEqual((sorted(H.names_in(h)), H.stat_in(h, 'new').st_size), (['f', 'made', 'new', 'sub'], 1))
        H.move_in(h, 'new', h, 'beside')
        H.move_in(h, 'beside', y, 'came')
        H.step(h, 'to', create=True).close()
        H.remove_in(h, 'f')
        H.remove_in(h, 'made', folder=True)
        self.assertEqual((sorted(os.listdir(self.x + '-old')), os.listdir(self.x), os.listdir(self.y)), (['sub', 'to'], ['f'], ['came']))
        self.assertEqual((H.real(h), H.path_of(h)), (os.path.realpath(self.x + '-old'),) * 2)
        self.assertEqual(self.read(os.path.join(self.x, 'f')), 'the other')

    def test_up_and_down(self):
        h = self.swap()
        with H.step(h, 'sub') as sub, H.step(sub, '..') as up, H.step(up, '..') as top:
            self.assertTrue(os.path.samestat(up.stat(), h.stat()))
            self.assertTrue(os.path.samestat(top.stat(), os.stat(self.d)))
        with H.hold(os.path.splitdrive(self.d)[0] + '\\') as root, H.step(root, '..') as above:
            self.assertTrue(os.path.samestat(root.stat(), above.stat()))

    def test_while_another_swaps_it(self):
        os.rmdir(self.junction(self.y, os.path.join(self.d, 'j')))
        self.write(r'y\f', 'NOT THIS')
        h = self.held(self.d)
        p = subprocess.Popen([sys.executable, '-S', '-c', SWAPPER, self.x, self.y], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(p.stdout.readline(), 'up\n')
            seen, end = {}, time.monotonic() + 1.5
            while time.monotonic() < end:
                try:
                    with H.step(h, 'x', folder=True) as x, H.open_in(x, 'f', 'r') as f:
                        got = f.read()
                except OSError as e:
                    got = e.errno
                seen[got] = seen.get(got, 0) + 1
        finally:
            swaps = int(p.communicate(timeout=25)[0])
        self.assertLessEqual(set(seen), {b'mine', errno.ENOTDIR, errno.ENOENT, errno.EACCES, errno.ELOOP}, seen)
        self.assertGreater(seen.get(b'mine', 0), 10, seen)
        self.assertGreater(swaps, 10)

    def test_gone(self):
        os.mkdir(os.path.join(self.x, 'e'))
        h, f = self.held(os.path.join(self.x, 'e')), H.open_in(self.held(self.x), 'f', 'rw')
        self.addCleanup(f.close)
        os.rmdir(os.path.join(self.x, 'e'))
        os.remove(os.path.join(self.x, 'f'))
        begun = time.monotonic()
        self.said(errno.ENOENT, 'n', H.open_in, h, 'n', 'new')
        self.said(errno.ENOENT, 'n', H.step, h, 'n', create=True)
        self.assertEqual(H.names_in(h), [])
        self.assertLess(time.monotonic() - begun, 1)
        os.mkdir(os.path.join(self.x, 'e'))
        with H.open_held(f, 'a') as again:
            again.write(b' more')
            again.seek(0)
            self.assertEqual(again.read(), b'mine more')


@only(plat.WINDOWS)
class Kinds(Hold):
    def test_what_is_held(self):
        link = self.junction(self.y, os.path.join(self.d, 'j'))
        for path, kw, want in ((self.x + r'\f', {}, errno.ENOTDIR), (link, {}, errno.ENOTDIR), (self.x + r'\f', {'follow': True}, errno.ENOTDIR),
                               (self.x + r'\f', {'read': True}, errno.ENOTDIR), (self.d + r'\none', {}, errno.ENOENT)):
            with self.subTest(path=path, **kw):
                self.said(want, path, H.hold, path, **kw)
        for sep in '\\/':
            self.said(errno.ENOTDIR, link + sep, H.hold, link + sep)      # Linux goes through it
        with H.hold(link, follow=True) as h:
            self.assertEqual((h.kind, h.link, H.real(h)), ('dir', None, os.path.realpath(self.y)))
        with H.hold(link, any_kind=True) as h:
            self.assertEqual((h.kind, h.link), ('link', self.y))
            self.assertTrue(stat.S_ISLNK(h.stat().st_mode))
        with H.hold(os.devnull, any_kind=True) as h:
            self.assertEqual(h.kind, 'other')

    def test_step(self):
        h = self.held(self.x)
        self.junction(self.y, os.path.join(self.x, 'j'))
        self.assertEqual({n: self.step(h, n).kind for n in H.names_in(h)}, {'f': 'file', 'j': 'link', 'sub': 'dir'})
        self.assertEqual(self.step(h, 'j').link, self.y)
        for how in ({'folder': True}, {'read': True}):
            for name in ('f', 'j'):
                self.said(errno.ENOTDIR, name, H.step, h, name, **how)
        self.assertEqual(self.step(h, 'f', create=True).kind, 'file')
        self.said(errno.ENOENT, 'none', H.step, h, 'none')
        self.assertEqual(self.step(h, 'sub').mount(), h.mount())
        h.let_me_in()

    def test_names_that_are_none(self):
        h = self.held(self.x)
        for name in ('', '.', r'sub\g', 'sub/g', r'\Windows', 'C:', 'f.', 'f ', 'nul', 'sub::$INDEX_ALLOCATION', 'f:s', 'a\0b'):
            for do in (H.step, H.stat_in, H.remove_in, lambda h, n: H.open_in(h, n, 'rw'), lambda h, n: H.link_in(h, n, self.y),
                       lambda h, n: H.move_in(h, 'f', h, n), lambda h, n: H.move_in(h, n, h, 'f')):
                self.said(errno.EINVAL, name, do, h, name)
        for do in (H.stat_in, H.remove_in, lambda h, n: H.open_in(h, n, 'rw')):
            if do is not H.stat_in:
                self.said(errno.EINVAL, '..', do, h, '..')
        self.assertEqual(sorted(os.listdir(self.x)), ['f', 'sub'])
        self.said(errno.ENAMETOOLONG, 'n' * 40000, H.step, h, 'n' * 40000)

    def test_as_the_system_sees_it(self):
        h = self.held(self.x)
        for mine, path in ((h.stat(), self.x), (H.stat_in(h, 'f'), self.x + r'\f'), (H.stat_in(h, 'sub'), self.x + r'\sub')):
            real = os.lstat(path)
            self.assertTrue(os.path.samestat(mine, real))
            self.assertEqual((mine.st_mode, mine.st_size, mine.st_mtime_ns, mine.st_nlink, mine.st_file_attributes & 0xFFFF),
                             (real.st_mode, real.st_size, real.st_mtime_ns, real.st_nlink, real.st_file_attributes & 0xFFFF))
        self.junction(self.y, os.path.join(self.x, 'j'))
        mine, real = H.stat_in(h, 'j'), os.lstat(os.path.join(self.x, 'j'))
        self.assertEqual((mine.st_mtime_ns, mine.st_reparse_tag, os.path.samestat(mine, real)), (real.st_mtime_ns, real.st_reparse_tag, True))

    def test_as_a_descriptor(self):
        h = self.held(self.x)
        self.assertFalse(os.get_inheritable(h.fileno()))
        with H.hold(h) as again, H.hold(h.fileno(), read=True) as third:
            self.assertEqual((H.real(again), H.names_in(third), H.real(h.fileno())), (H.real(h), H.names_in(h), H.real(h)))
        self.assertTrue(platfile.mine(h))
        platfile.make_private(h)
        self.assertEqual(platfile.private_why(h, strict=True), '')
        fd = H.hold(self.y).detach()
        os.close(fd)
        with H.hold(self.y) as y:
            y.close()
        self.said(errno.EBADF, None, y.fileno)


@only(plat.WINDOWS)
class Inside(Hold):
    def test_open_each_way(self):
        h = self.held(self.x)
        for how, there, none in (('r', b'', None), ('rw', b'Xine', b'X'), ('w', b'X', b'X'), ('a', b'mineX', b'X'), ('add', b'mineX', None), ('touch', b'mine', b'')):
            with self.subTest(how=how):
                self.write(r'x\f', 'mine')
                with H.open_in(h, 'f', how) as f:
                    self.assertFalse(os.get_inheritable(f.fileno()))
                    if how == 'r':
                        self.assertEqual(f.read(), b'mine')
                    elif how != 'touch':
                        f.write(b'X')
                if how != 'r':
                    self.assertEqual(self.read(self.x + r'\f').encode(), there)
                if none is None:
                    self.said(errno.ENOENT, 'n', H.open_in, h, 'n', how)
                    continue
                with H.open_in(h, 'n', how) as f:
                    f.write(none)
                self.assertEqual(self.read(self.x + r'\n').encode(), none)
                H.remove_in(h, 'n')
        self.said(errno.EEXIST, 'f', H.open_in, h, 'f', 'new')
        self.assertRaises(ValueError, H.open_in, h, 'f', 'x')

    def test_open_what_is_no_plain_file(self):
        h = self.held(self.x)
        self.junction(self.y, os.path.join(self.x, 'j'))
        for how in ('r', 'rw', 'a', 'w', 'add', 'touch', 'new'):
            for name, want in (('sub', errno.EISDIR), ('j', errno.ELOOP)):
                with self.subTest(how=how, name=name):
                    self.said(errno.EEXIST if how == 'new' else want, name, H.open_in, h, name, how)
        self.said(errno.EISDIR, 'sub', H.open_held, self.step(h, 'sub'), 'r')
        self.said(errno.ELOOP, 'j', H.open_held, self.step(h, 'j'), 'r')
        self.assertEqual(os.listdir(self.y), [])

    def test_private(self):
        h = self.held(self.x)
        H.open_in(h, 'p', 'new', private=True).close()
        H.open_in(h, 'q', 'new', mode=0o600).close()
        self.step(h, 'd', create=True)
        self.write(r'x\d\below', 'x')
        for name in ('p', 'q', 'd', r'd\below'):
            self.assertEqual(platfile.private_why(os.path.join(self.x, name), strict=True), '', name)

    def test_open_held(self):
        h = self.held(self.x)
        with H.step(h, 'f') as f:
            os.rename(self.x + r'\f', self.x + r'\g')
            self.write(r'x\f', 'the other')
            self.assertEqual(self.text(H.open_held(f, 'r')), b'mine')
            with H.open_held(f, 'add') as g:
                g.write(b'+')
        self.assertEqual(self.read(self.x + r'\g'), 'mine+')

    def test_names(self):
        h = self.held(self.y)
        self.assertEqual(H.names_in(h), [])
        for i in range(700):
            self.write(r'y\%s%03d' % ('n' * 100, i), '')      # more than one answer of the system holds
        with H.hold(self.y, read=True) as r:
            self.assertEqual(H.names_in(r), sorted(os.listdir(self.y)))
            self.assertEqual((len(H.names_in(r)), len(H.names_in(r, 5)), H.names_in(h, 0)), (700, 5, []))

    def test_remove(self):
        h = self.held(self.x)
        self.write(r'x\sub\deep', '')
        self.said(errno.EISDIR, 'sub', H.remove_in, h, 'sub')
        self.said(errno.ENOTDIR, 'f', H.remove_in, h, 'f', folder=True)
        self.said(errno.ENOTEMPTY, 'sub', H.remove_in, h, 'sub', folder=True)
        self.said(errno.ENOENT, 'none', H.remove_in, h, 'none')
        self.write(r'y\stays', '')
        self.junction(self.y, os.path.join(self.x, 'j'))
        self.said(errno.ENOTDIR, 'j', H.remove_in, h, 'j', folder=True)
        H.remove_in(h, 'j')
        os.chmod(self.x + r'\f', stat.S_IREAD)
        with platfile.open_plain(self.x + r'\f'):
            H.remove_in(h, 'f')
            self.assertEqual((os.listdir(self.x), os.listdir(self.y)), (['sub'], ['stays']))

    def test_remove_waits_for_another(self):
        h, fh = self.held(self.x), open(self.x + r'\f')      # python's open lets nobody remove it
        t = threading.Timer(0.3, fh.close)
        t.start()
        H.remove_in(h, 'f')
        t.join()
        self.assertEqual(os.listdir(self.x), ['sub'])

    def test_move(self):
        x, y = self.held(self.x), self.held(self.y)
        self.write(r'y\old', 'old')
        with platfile.open_plain(self.y + r'\old'):
            H.move_in(x, 'f', y, 'old')
        self.assertEqual(self.read(self.y + r'\old'), 'mine')
        self.said(errno.ENOTDIR, 'old', H.move_in, x, 'sub', y, 'old')
        self.said(errno.EISDIR, 'sub', H.move_in, y, 'old', x, 'sub')
        os.mkdir(self.y + r'\empty')
        H.move_in(x, 'sub', y, 'empty')
        self.assertEqual((os.listdir(self.x), sorted(os.listdir(self.y))), ([], ['empty', 'old']))

    def test_link(self):
        h = self.held(self.x)
        os.rmdir(self.junction(self.y, os.path.join(self.x, 'to')))
        H.link_in(h, 'to', r'..\y')
        self.assertEqual((self.step(h, 'to').link, platfile.read_link(self.x + r'\to')), (os.path.realpath(self.y),) * 2)
        self.said(errno.EEXIST, 'to', H.link_in, h, 'to', self.y)
        H.link_in(h, 'new', os.path.join(self.x, 'sub'))
        H.move_in(h, 'new', h, 'to')      # as aos-link changes one
        self.assertEqual(self.step(h, 'to').link, self.x + r'\sub')
        if plat.why_not(plat.LINK_FILE):
            self.assertRaises(plat.NotHere, H.link_in, h, 'file', 'f')
            self.assertFalse(os.path.lexists(self.x + r'\file'))

    def test_copy_mode(self):
        h = self.held(self.x)
        self.junction(self.y, os.path.join(self.x, 'j'))
        self.said(errno.ELOOP, 'j', H.copy_mode, self.step(h, 'j'), h)
        self.said(errno.EOPNOTSUPP, 'j', H.copy_mode, h, self.step(h, 'j'))
        src = self.write('src', 'x')
        os.utime(src, ns=(10 ** 18, 10 ** 18 + 5 * 10 ** 9))
        os.chmod(src, stat.S_IREAD)
        with platfile.open_plain(src) as s, H.open_in(h, 'dst', 'new', private=True) as d:
            d.write(b'text')
            H.copy_mode(s, d, times=True)
        st = os.stat(self.x + r'\dst')
        self.assertEqual((st.st_mtime_ns, st.st_mode & 0o222, st.st_size), (10 ** 18 + 5 * 10 ** 9, 0, 4))
        with H.hold(self.x) as a, H.hold(self.y) as b:
            os.utime(self.x, ns=(10 ** 18, 10 ** 18))
            H.copy_mode(a, b, times=True)
        self.assertEqual(os.stat(self.y).st_mtime_ns, 10 ** 18)
        for p in (src, self.x + r'\dst'):
            os.chmod(p, stat.S_IWRITE)

    def test_read_at(self):
        with platfile.open_plain(self.x + r'\f', 'a') as f:
            f.seek(1)
            read_at = plat.backend('file').read_at
            self.assertEqual((read_at(f, 2, 2), read_at(f.fileno(), 9, 1), read_at(f, 9, 50), f.tell()), (b'ne', b'ine', b'', 1))


if __name__ == '__main__':
    unittest.main()
