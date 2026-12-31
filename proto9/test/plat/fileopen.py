#!/usr/bin/env python3
# fileopen.py: the plain opens of platfile: each way, what is no plain file, links, rights, with a lock, and while others replace it.
import errno, os, subprocess, sys, threading, time, unittest

sys.dont_write_bytecode = True
from file import Case, needs, only  # noqa: E402  (test/plat/file.py; it puts lib/ on the path)
import plat  # noqa: E402
import platfile  # noqa: E402


class Open(Case):
    def test_each_way(self):
        rows = {'r': (b'abc', FileNotFoundError), 'rw': (b'Xbc', b'X'), 'w': (b'X', b'X'), 'a': (b'abcX', b'X'),
                'add': (b'abcX', FileNotFoundError), 'new': (FileExistsError, b'X'), 'touch': (b'abc', b'')}
        for how, wants in rows.items():
            for name, want in zip((self.write('there-' + how, 'abc'), os.path.join(self.d, 'none-' + how)), wants):
                with self.subTest(how=how, name=name):
                    if isinstance(want, type):
                        self.assertRaises(want, platfile.open_plain, name, how)
                        continue
                    with platfile.open_plain(name, how) as f:
                        self.assertFalse(os.get_inheritable(f.fileno()))
                        self.assertEqual((f.readable(), f.writable()), (how in ('r', 'rw', 'a'), how != 'r'))
                        if how not in ('r', 'touch'):
                            f.write(b'X')
                    self.assertEqual(self.read(name).encode(), want)

    def test_a_reads_what_is_there(self):
        with platfile.open_plain(self.write('f', 'abc'), 'a') as f:
            f.seek(1)
            self.assertEqual(f.read(1), b'b')
            f.write(b'X')
        self.assertEqual(self.read(os.path.join(self.d, 'f')), 'abcX')

    def refused(self, want, path, how='r', **kw):
        with self.assertRaises(OSError) as got:
            platfile.open_plain(path, how, **kw)
        self.assertEqual((got.exception.errno, got.exception.filename), (want, path))

    def test_not_plain(self):
        for how in ('r', 'rw', 'a', 'w', 'add', 'touch'):
            for path, want in ((os.devnull, errno.EINVAL), (self.d, errno.EISDIR)):
                with self.subTest(how=how, path=path):
                    self.refused(want, path, how)
                    self.assertIn(want, platfile.NOT_PLAIN)
        self.refused(errno.EEXIST, self.d, 'new')
        self.assertRaises(ValueError, platfile.open_plain, self.path, 'x')
        self.assertRaises(ValueError, platfile.open_plain, self.path + '\0x', 'rw')
        self.assertRaises(ValueError, platfile.lock, self.path + '\0x')
        self.assertEqual(os.listdir(self.d), [])

    @needs(plat.LINK_FILE)
    def test_link(self):
        real, link = self.write('real', 'abc'), os.path.join(self.d, 'link')
        os.symlink(real, link)
        self.refused(errno.ELOOP, link)
        self.refused(errno.EEXIST, link, 'new', follow=True)
        with platfile.open_plain(link, follow=True) as f:
            self.assertEqual(f.read(), b'abc')

    @needs(plat.LINK_DIR)
    def test_link_to_a_folder(self):
        link = os.path.join(self.d, 'link')
        os.mkdir(os.path.join(self.d, 'to'))
        platfile.make_link('to', link)
        for how in ('r', 'rw', 'w', 'a', 'add', 'touch'):
            with self.subTest(how=how):
                self.refused(errno.ELOOP, link, how)
        self.refused(errno.EISDIR, link, follow=True)

    def test_locked_and_written_as_a_pid_file(self):
        with platfile.open_plain(self.path, 'rw', mode=0o644) as f:
            self.assertIsNotNone(platfile.lock(f, wait=False))
            f.truncate(0)
            f.seek(0)
            f.write(b'123\n')
            with platfile.open_plain(self.path) as g:
                self.assertIsNone(platfile.lock(g, shared=True, wait=False))
                self.assertEqual(g.read(32), b'123\n')
            self.assertFalse(self.free())
            f.truncate(0)
        self.assertTrue(self.free())
        self.assertEqual(self.read(self.path), '')

    def test_lock_and_rights_of_each_way(self):
        for how in ('r', 'rw', 'w', 'a', 'add', 'new', 'touch'):
            with self.subTest(how=how):
                name = os.path.join(self.d, how) if how == 'new' else self.write(how, 'abc')
                with platfile.open_plain(name, how) as f:
                    platfile.lock(f, wait=False).release()
                    platfile.make_private(f)
                    self.assertEqual(platfile.private_why(f, strict=True), '')

    def test_replaced_and_removed_while_open(self):
        for how in ('r', 'rw', 'w', 'a', 'add', 'touch'):
            with self.subTest(how=how):
                name = self.write(how, 'old')
                began = time.monotonic()
                with platfile.open_plain(name, how):
                    platfile.replace(self.write('new', 'new'), name)
                    self.assertEqual(self.read(name), 'new')
                with platfile.open_plain(name, how):
                    platfile.remove(name)
                self.assertFalse(os.path.lexists(name))
                self.assertLess(time.monotonic() - began, 1)

    def test_two_that_add(self):
        with platfile.open_plain(self.path, 'a') as f, platfile.open_plain(self.path, 'add') as g:
            for i in range(3):
                f.write(b'f')
                g.write(b'g')
        self.assertEqual(self.read(self.path), 'fgfgfg')


@only(plat.UNIX)
class OpenOnUnix(Case):
    def test_fifo(self):
        fifo = os.path.join(self.d, 'fifo')
        os.mkfifo(fifo)
        for how, at in (('r', errno.EINVAL), ('rw', errno.EINVAL), ('a', errno.EINVAL), ('w', errno.ENXIO), ('add', errno.ENXIO)):
            with self.subTest(how=how):
                with self.assertRaises(OSError) as got:
                    platfile.open_plain(fifo, how)
                self.assertEqual((got.exception.errno, got.exception.filename), (at, fifo))

    def test_modes(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        for name, kw, want in (('a', {}, 0o644), ('b', {'private': True}, 0o600), ('c', {'mode': 0o640}, 0o640)):
            path = os.path.join(self.d, name)
            platfile.open_plain(path, 'new', **kw).close()
            self.assertEqual(os.stat(path).st_mode & 0o777, want)
        platfile.open_plain(os.path.join(self.d, 'a'), 'rw', private=True).close()
        self.assertEqual(os.stat(os.path.join(self.d, 'a')).st_mode & 0o777, 0o644)
        os.umask(0)      # the mode is the one of the making, not what a umask left of a wider one
        platfile.open_plain(os.path.join(self.d, 'e'), 'new', private=True).close()
        self.assertEqual(os.stat(os.path.join(self.d, 'e')).st_mode & 0o777, 0o600)


@only(plat.WINDOWS)
class OpenOnWindows(Case):
    def icacls(self, *words):
        subprocess.run(['icacls', *words], check=True, stdout=subprocess.DEVNULL)

    def test_private_when_made(self):
        self.icacls(self.d, '/grant', '*S-1-1-0:(OI)(CI)(R)')
        for name, how, kw, want in (('a', 'new', {}, 'rights for Everyone'), ('b', 'new', {'private': True}, ''), ('c', 'rw', {'mode': 0o600}, ''),
                                    ('d', 'a', {'private': True}, ''), ('a', 'rw', {'private': True}, 'rights for Everyone')):
            with self.subTest(name=name, how=how):
                with platfile.open_plain(os.path.join(self.d, name), how, **kw) as f:
                    self.assertEqual(platfile.private_why(f, strict=True), want)

    def test_a_real_refusal_comes_at_once(self):
        name = self.write('f', 'abc')
        os.chmod(name, 0o400)
        self.addCleanup(os.chmod, name, 0o600)
        began = time.monotonic()
        self.assertRaises(PermissionError, platfile.open_plain, name, 'rw')
        self.icacls(name, '/deny', '*S-1-1-0:(RD)')
        self.addCleanup(self.icacls, name, '/remove:d', '*S-1-1-0')
        self.assertRaises(PermissionError, platfile.open_plain, name)
        self.assertLess(time.monotonic() - began, 1)

    def test_held_alone_or_going_is_tried_again(self):
        import _winapi
        import ctypes
        going = ctypes.WinDLL('kernel32').SetFileInformationByHandle
        name = self.write('f', 'abc')
        for share, remove in ((0, False), (7, True)):      # held alone; open, and gone once that is closed
            with self.subTest(remove=remove):
                h = _winapi.CreateFile(name, 0x80010000, share, 0, 3, 0, 0)      # GENERIC_READ | DELETE, OPEN_EXISTING
                if remove:
                    self.assertTrue(going(ctypes.c_void_p(h), 4, ctypes.byref(ctypes.c_ubyte(1)), 1))      # FileDispositionInfo
                t = threading.Timer(0.3, _winapi.CloseHandle, (h,))
                t.start()
                began = time.monotonic()
                try:
                    if remove:
                        self.assertRaises(FileNotFoundError, platfile.open_plain, name)
                    else:
                        with platfile.open_plain(name) as f:
                            self.assertEqual(f.read(), b'abc')
                    self.assertGreater(time.monotonic() - began, 0.2)
                finally:
                    t.join()


if __name__ == '__main__':
    unittest.main()
