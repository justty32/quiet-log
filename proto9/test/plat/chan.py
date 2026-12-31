# chan.py: platchan and who stands on it, against sockets, pointer files and listeners this test makes itself; every wait has a limit.
import errno, io, os, socket, struct, subprocess, sys, tempfile, threading, time, unittest
from unittest import mock

sys.dont_write_bytecode = True
BASE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import aos_req  # noqa: E402
import aos_sock  # noqa: E402
import kernold  # noqa: E402
import plat  # noqa: E402
import platchan  # noqa: E402
try:
    import aos_serve  # noqa: E402
    import mailput  # noqa: E402
except (ImportError, AttributeError):      # no fcntl, no O_PATH: they do not load on Windows yet
    if hasattr(socket, 'AF_UNIX'):
        raise

WAIT = 10      # seconds: no wait of this file is longer
ROOT = hasattr(os, 'geteuid') and os.geteuid() == 0
unix_only = unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'it opens unix sockets, O_PATH or /proc')


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def at(self, name):
        return os.path.join(self.tmp, name)

    def keep(self, thing):
        self.addCleanup(thing.close)
        return thing

    def thread(self, target, *args):
        t = threading.Thread(target=target, args=args, daemon=True)
        t.start()
        self.addCleanup(t.join, WAIT)
        return t

    def raw_unix(self, name, backlog=None):
        """A socket bound at name (listening when backlog is given), not through the layer."""
        s = self.keep(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        platchan.unix_addr(self.at(name), s.bind)
        if backlog is not None:
            s.listen(backlog)
        return s

    def write(self, name, data, mode=None):
        with open(self.at(name), 'wb') as f:
            f.write(data)
        if mode is not None:
            os.chmod(self.at(name), mode)
        return self.at(name)

    def tcp(self, backlog=8):
        s = self.keep(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
        s.settimeout(WAIT)
        s.bind(('127.0.0.1', 0))
        s.listen(backlog)
        return s

    def pointer(self, port, name='p.sock'):
        return self.write(name, b'tcp 127.0.0.1:%d tok\n' % port)

    def served(self, say=b'ok\n', name='p.sock'):
        """A listener of ours behind a pointer file -> (path, a function giving the next caller, the token line read, say sent)."""
        s = self.tcp()

        def next_one():
            c = self.keep(s.accept()[0])
            c.settimeout(WAIT)
            line = b''
            while not line.endswith(b'\n'):
                b = c.recv(1)
                if not b:
                    break
                line += b
            if say:
                c.sendall(say)
            return c
        return self.pointer(s.getsockname()[1], name), next_one

    def dial(self, say=b'ok\n'):
        """-> (the connected client, the server's side)."""
        path, next_one = self.served(say)
        got = []
        t = self.thread(lambda: got.append(next_one()))
        c = self.keep(platchan.connect(path))
        t.join(WAIT)
        return c, got[0]

    def read_all(self, c):
        data = []
        while True:
            b = c.recv(65536)
            if not b:
                return b''.join(data)
            data.append(b)


@unix_only
class Listening(Case):
    def test_listen_connect_and_long_path(self):
        deep = self.at('d' * 60 + '/' + 'e' * 60)
        os.makedirs(deep)
        for path in (self.at('s.sock'), os.path.join(deep, 's.sock')):
            srv = self.keep(platchan.listen(path))
            c = self.keep(platchan.connect(path))
            self.assertIsNone(c.gettimeout())
            s = self.keep(srv.accept())
            c.sendall(b'hi')
            self.assertEqual(s.recv(10), b'hi')
            self.assertTrue(platchan.is_chan(path))
            self.assertTrue(aos_sock.is_sock(path))

    def test_leftover_and_close(self):
        path = self.write('s.sock', b'something else')
        self.assertFalse(platchan.is_chan(path))
        srv = platchan.listen(path)
        self.assertTrue(platchan.is_chan(path))
        srv._sock.shutdown(socket.SHUT_RDWR)
        self.assertFalse(srv.closed)
        srv.close()
        self.assertTrue(srv.closed)
        self.assertFalse(os.path.lexists(path))
        self.write('s.sock', b'new')
        srv.close()      # a second close takes the file away again
        self.assertFalse(os.path.lexists(path))
        self.assertRaises(OSError, srv.accept)

    def test_close_wakes_accept(self):
        srv = platchan.listen(self.at('s.sock'))
        got = []

        def take():
            try:
                srv.accept()
            except OSError as e:
                got.append(e)
        t = self.thread(take)
        time.sleep(0.1)
        srv.close()
        t.join(WAIT)
        self.assertEqual(len(got), 1)

    def test_accept_goes_on_after_emfile(self):
        real = platchan.listen
        failed = []

        def listen(path):
            srv = real(path)
            accept = srv.accept

            def once():
                if not failed:
                    failed.append(1)
                    raise OSError(errno.EMFILE, 'Too many open files')
                return accept()
            srv.accept = once
            return srv
        with mock.patch.object(platchan, 'listen', listen), mock.patch.object(aos_serve, 'logline', lambda *a: None):
            srv = aos_serve.serve(self.at('s.sock'), lambda argv, stdin, out: out.write(' '.join(argv)) or 0)
            self.addCleanup(aos_serve.stop_serving_all, [srv])
            self.assertEqual(aos_req.capture(self.at('s.sock'), ['a', 'b'], timeout=WAIT), (0, 'a b'))
        self.assertEqual(failed, [1])


@unix_only
class Caller(Case):
    cap = 'caller'

    def test_pid(self):
        srv = self.keep(platchan.listen(self.at('s.sock')))
        self.keep(platchan.connect(self.at('s.sock')))
        s = self.keep(srv.accept())
        self.assertEqual(platchan.caller(s), os.getpid())

    def test_cannot_tell(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.close()
        self.assertIsNone(platchan.caller(s))


@unix_only
class HangUp(Case):
    def pair(self):
        a, b = socket.socketpair()
        return self.keep(a), self.keep(b)

    def test_three_endings(self):
        a, b = self.pair()
        self.assertFalse(platchan.hung_up(a))
        b.shutdown(socket.SHUT_WR)
        self.assertFalse(platchan.hung_up(a))
        b.close()
        self.assertTrue(platchan.hung_up(a))
        self.assertTrue(platchan.hung_up(a.fileno()))
        a, b = self.pair()
        a.sendall(b'unread')
        b.close()
        self.assertTrue(platchan.hung_up(a))

    def test_what_comes_through(self):
        a, _ = self.pair()
        a.close()
        self.assertRaises(ValueError, platchan.hung_up, a)
        self.assertRaises(AttributeError, platchan.hung_up, None)
        for f in (lambda c: platchan.comes(c, 0), platchan.input_ended):
            self.assertRaises(ValueError, f, a)

    def test_input(self):
        a, b = self.pair()
        t0 = time.monotonic()
        self.assertFalse(platchan.comes(a, 0.1))
        self.assertGreaterEqual(time.monotonic() - t0, 0.09)
        b.sendall(b'unread')
        self.assertEqual((platchan.comes(a, WAIT), platchan.input_ended(a)), (True, False))
        b.shutdown(socket.SHUT_WR)
        self.assertTrue(platchan.input_ended(a))
        self.assertEqual(a.recv(10), b'unread')
        self.assertEqual((platchan.comes(a, 0), platchan.input_ended(a), platchan.hung_up(a)), (True, True, False))

    def test_wait(self):
        a, b = self.pair()
        t0 = time.monotonic()
        self.assertFalse(platchan.wait_hung_up(a, 0.1))
        self.assertGreaterEqual(time.monotonic() - t0, 0.09)
        self.thread(lambda: (time.sleep(0.1), b.close()))
        self.assertTrue(platchan.wait_hung_up(a, WAIT))
        self.assertTrue(platchan.wait_hung_up(a.fileno()))      # no limit: it has hung up already


class Errors(Case):
    def says(self, kind, text, path, **kw):
        with self.assertRaises(OSError) as c:
            platchan.connect(path, **kw)
        self.assertIs(type(c.exception), kind)
        self.assertEqual((str(c.exception), c.exception.errno, c.exception.strerror), (text, None, None))

    def test_no_longer_a_sock(self):
        for path in (self.at('none.sock'), self.write('plain.sock', b'x')):
            self.says(FileNotFoundError, path + ' is no longer a sock', path)
        self.says(FileNotFoundError, 'NAME is no longer a sock', self.at('none.sock'), name='NAME')

    @unix_only
    def test_cannot_look(self):
        path = self.write('plain.sock', b'x') + '/below'      # ENOTDIR: not "not there"
        self.says(OSError, path + ' is no longer a sock', path)

    @unittest.skipIf(ROOT, 'root may write anything')
    def test_not_writable(self):
        path = self.write('ro.sock', b'x', 0o444)
        self.says(OSError, path + ' is no longer a sock', path)

    @unix_only
    def test_refused_and_full(self):
        self.raw_unix('dead.sock')
        self.assertRaises(ConnectionRefusedError, platchan.connect, self.at('dead.sock'))
        self.raw_unix('full.sock', backlog=0)
        first = self.keep(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        first.connect(self.at('full.sock'))
        with self.assertRaises(BlockingIOError) as c:
            platchan.connect(self.at('full.sock'))
        self.assertEqual(c.exception.errno, errno.EAGAIN)

    @unix_only
    def test_timeout_texts(self):
        self.raw_unix('s.sock', backlog=1)
        with mock.patch.object(socket.socket, 'connect', side_effect=socket.timeout):
            self.says(TimeoutError, 'no answer within 5 s', self.at('s.sock'))
            self.says(TimeoutError, 'no answer within 1 s', self.at('s.sock'), wait=1.0)
            self.says(TimeoutError, 'no answer within 1 s', self.pointer(9))

    @unix_only
    def test_box_check_stays_above(self):
        srv = self.keep(platchan.listen(self.at('s.sock')))
        fd = os.open(self.at('s.sock'), os.O_PATH)
        with mock.patch('aos_box.sock_fd', lambda p: fd):
            self.keep(aos_sock.connect(self.at('s.sock')))
        self.assertRaises(OSError, os.fstat, fd)      # closed by connect
        self.keep(srv.accept())
        self.assertIs(aos_sock.NotOk, platchan.NotOk)
        self.assertIs(aos_sock.NoAnswer, platchan.NoAnswer)


def old_sock_answers(path, timeout=1.0):
    """kernold.sock_answers as it was before the layer, copied."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        aos_sock.unix_addr(path, s.connect)
        return True
    except (FileNotFoundError, ConnectionRefusedError):
        return False
    except OSError:
        return True
    finally:
        s.close()


class SockAnswers(Case):
    def both(self, path, want):
        self.assertEqual((old_sock_answers(path), kernold.sock_answers(path)), (want, want), path)

    @unix_only
    def test_seven(self):
        self.raw_unix('live.sock', backlog=8)
        self.both(self.at('live.sock'), True)
        self.raw_unix('dead.sock')
        self.both(self.at('dead.sock'), False)
        self.raw_unix('full.sock', backlog=0)
        first = self.keep(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        first.connect(self.at('full.sock'))
        self.both(self.at('full.sock'), True)
        deep = self.at('d' * 60 + '/' + 'e' * 60)
        os.makedirs(deep)
        long = os.path.join(deep, 's.sock')
        s = self.keep(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        platchan.unix_addr(long, s.bind)
        s.listen(8)
        self.both(long, True)
        self.both(self.write('plain.sock', b'x'), False)
        os.mkdir(self.at('folder.sock'))
        self.both(self.at('folder.sock'), False)
        self.both(self.at('none.sock'), False)

    @unix_only
    @unittest.skipIf(ROOT, 'root may write anything')
    def test_not_writable(self):
        self.both(self.write('ro.sock', b'x', 0o444), True)
        os.mkdir(self.at('ro.d'), 0o555)
        self.both(self.at('ro.d'), True)

    @unix_only
    def test_fifo(self):
        os.mkfifo(self.at('fifo.sock'))
        self.both(self.at('fifo.sock'), False)

    test_fifo.cap = 'fifo'

    def test_pointer_live(self):
        path, next_one = self.served()
        self.thread(next_one)
        self.assertTrue(kernold.sock_answers(path))

    def test_pointer_dead(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
        try:      # bound and not listening: refused, and nobody else can take the port meanwhile
            self.assertFalse(kernold.sock_answers(self.pointer(port)))
        finally:
            s.close()

    def test_pointer_silent(self):
        path, next_one = self.served(say=b'')
        self.thread(next_one)
        self.assertTrue(kernold.sock_answers(path, timeout=0.3))

    def test_pointer_wrong_word(self):
        path, next_one = self.served(say=b'no\n')
        self.thread(next_one)
        self.assertFalse(kernold.sock_answers(path))

    def instance(self, name, record):
        """The folder of a proc of a kernel, with the text record as its ns/list.json (None: no record) -> its name below tmp."""
        inst = 'kernel/procs/' + name
        os.makedirs(self.at(inst + '/ns'))
        if record is not None:
            self.write(inst + '/ns/list.json', record)
        return inst

    @unix_only
    def test_pointer_shut_in(self):
        inst = self.instance('in', b'{"net": false}')
        s = self.tcp()
        path = self.pointer(s.getsockname()[1], inst + '/.sock')
        os.symlink(path, self.at('link.sock'))      # into the instance from outside
        for p in (path, self.at('link.sock')):
            self.both(p, False)
        s.settimeout(0.3)
        self.assertRaises(socket.timeout, s.accept)      # nothing arrived at the port

    def test_pointer_not_shut_in(self):
        for name, record in (('none', None), ('limits', b'{"mem": 1}')):
            path, next_one = self.served(name=self.instance(name, record) + '/.sock')
            got = []
            t = self.thread(lambda: got.append(next_one()))
            self.assertTrue(kernold.sock_answers(path), name)
            t.join(WAIT)
            self.assertEqual(len(got), 1, name)      # it was dialled

    @unix_only
    def test_socket_shut_in(self):
        inst = self.instance('in', b'{"net": false}')
        self.raw_unix(inst + '/live.sock', backlog=8)
        self.both(self.at(inst + '/live.sock'), True)
        self.raw_unix(inst + '/dead.sock')
        self.both(self.at(inst + '/dead.sock'), False)
        self.raw_unix(inst + '/full.sock', backlog=0)
        first = self.keep(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        platchan.unix_addr(self.at(inst + '/full.sock'), first.connect)
        self.both(self.at(inst + '/full.sock'), True)
        self.both(self.at(inst + '/none.sock'), False)


def with_no_descriptor(f, *args):
    """f(*args) while this process can open nothing more."""
    import resource      # not there on Windows: the file must load
    old = resource.getrlimit(resource.RLIMIT_NOFILE)
    held = [os.open(os.devnull, os.O_RDONLY)]
    try:
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(128, old[0]), old[1]))
        try:
            while True:
                held.append(os.dup(held[0]))
        except OSError as e:
            if e.errno != errno.EMFILE:
                raise
        return f(*args)
    finally:
        for fd in held:
            os.close(fd)
        resource.setrlimit(resource.RLIMIT_NOFILE, old)


@unix_only
class Unread(Case):
    """A plain file that cannot be read: cannot tell, not "surely nobody"."""

    def test_no_free_descriptor(self):
        for path in (self.write('plain.sock', b'x'), self.served()[0]):
            fd = os.open(path, os.O_PATH)
            self.addCleanup(os.close, fd)
            self.assertIs(with_no_descriptor(kernold.sock_answers, path), True, path)
            self.assertIsNone(with_no_descriptor(mailput.hand, fd, ['put'], b'', '/R', False), path)

            def error():
                try:
                    platchan.connect(path)
                except OSError as e:
                    return type(e), str(e)
            self.assertEqual(with_no_descriptor(error), (OSError, path + ' is no longer a sock'))
        self.assertFalse(with_no_descriptor(kernold.sock_answers, self.at('none.sock')))

    @unittest.skipIf(ROOT, 'root may read anything')
    def test_write_only(self):
        for data in (b'x', b'tcp 127.0.0.1:9 tok\n'):
            self.write('wo.sock', data)
            os.chmod(self.at('wo.sock'), 0o200)
            self.assertFalse(kernold.sock_answers(self.at('wo.sock')), data)
            os.chmod(self.at('wo.sock'), 0o600)      # to be written again


class Cut(Case):
    """The cases of a caller that is cut off, on TCP through a pointer file."""

    def linger(self, c):
        return struct.unpack('ii', c.getsockopt(socket.SOL_SOCKET, socket.SO_LINGER, 8))

    @unix_only
    def test_linger(self):
        c, _ = self.dial()
        self.assertEqual(self.linger(c), (1, 0))
        self.keep(platchan.listen(self.at('u.sock')))
        self.assertEqual(self.linger(self.keep(platchan.connect(self.at('u.sock')))), (0, 0))

    def test_whole_input_ends(self):
        c, s = self.dial()
        c.sendall(b'all of it')
        c.shutdown(socket.SHUT_WR)
        self.assertEqual(self.read_all(s), b'all of it')

    def test_close_resets(self):
        c, s = self.dial()
        c.sendall(b'half')
        c.close()
        self.assertRaises(ConnectionResetError, self.read_all, s)

    def child(self, end):
        path, next_one = self.served()
        code = ('import os, sys, time\nsys.path.insert(0, sys.argv[1])\nimport platchan\nc = platchan.connect(sys.argv[2])\n'
                'c.sendall(b"half")\n' + end)
        p = subprocess.Popen([sys.executable, '-B', '-c', code, os.path.join(BASE, 'plat'), path])

        def done():
            if p.poll() is None:
                p.kill()
            p.wait(timeout=WAIT)
        self.addCleanup(done)
        return p, next_one()

    def test_exit_resets(self):
        p, s = self.child('os._exit(0)\n')
        p.wait(timeout=WAIT)
        self.assertRaises(ConnectionResetError, self.read_all, s)

    def test_kill_resets(self):
        p, s = self.child('time.sleep(20)\n')
        self.assertEqual(s.makefile('rb', buffering=0).read(4), b'half')
        p.kill()
        p.wait(timeout=WAIT)
        self.assertRaises(ConnectionResetError, self.read_all, s)

    def test_big_answer_whole(self):
        c, s = self.dial()
        big = b'x' * (3 << 20)

        def answer():
            self.read_all(s)
            s.sendall(big)
            s.shutdown(socket.SHUT_RDWR)
            s.close()
        c.shutdown(socket.SHUT_WR)
        self.thread(answer)
        c.settimeout(WAIT)
        self.assertEqual(len(self.read_all(c)), len(big))

    def test_give_up_tcp(self):
        c, s = self.dial()
        got = []

        def reader():
            try:
                got.append(c.recv(10))
            except OSError:      # so on Windows
                got.append(b'')
            c.close()      # as aos_req.stream: a second close, quiet
        t = self.thread(reader)
        time.sleep(0.1)
        platchan.give_up(c)
        t.join(WAIT)
        self.assertEqual((t.is_alive(), got), (False, [b'']))
        self.assertRaises(ConnectionResetError, self.read_all, s)

    @unix_only
    def test_give_up_unix(self):
        srv = self.keep(platchan.listen(self.at('u.sock')))
        c = self.keep(platchan.connect(self.at('u.sock')))
        s = self.keep(srv.accept())
        platchan.give_up(c)
        self.assertNotEqual(c.fileno(), -1)      # not closed: as before
        self.assertTrue(platchan.hung_up(s))

    def test_stream_gives_up(self):
        """aos_req.stream over a pointer file: its own caller is gone, so the server sees a reset, not an end."""
        path, next_one = self.served()
        seen = []

        def server():
            s = next_one()
            try:
                self.read_all(s)
                seen.append('end')
            except ConnectionResetError:
                seen.append('reset')

        class Gone:
            def read1(self, n):
                raise ConnectionResetError
        t = self.thread(server)
        out = io.BytesIO()
        rc = []
        u = self.thread(lambda: rc.append(aos_req.stream(path, ['x'], Gone(), out.write)))
        t.join(WAIT)
        u.join(WAIT)
        self.assertEqual((seen, rc), (['reset'], [125]))


@unix_only
class Mail(Case):
    """The table of mailput: what connect raises -> what comes of the letter, for a socket file and for a plain file."""

    def put(self, unix, raised):
        def connect(at, wait=None):
            self.seen = (at, wait)
            raise raised
        with mock.patch.object(platchan, 'connect', connect):
            return mailput.hand(7, ['put'], b'', '/R', unix)

    def test_table(self):
        busy = lambda how: (126, mailput.busy('/R', how), 'not')
        cannot = lambda why: (126, f'cannot reach /R ({why}): the letter is not in', 'not')
        rows = [  # what, socket file, plain file
            (FileNotFoundError('x'), None, None),
            (ConnectionRefusedError(errno.ECONNREFUSED, 'Connection refused'), None, None),
            (TimeoutError('x'), busy('it did not let the letter in within 5 s'), None),
            (BlockingIOError(errno.EAGAIN, 'again'), busy('it lets no more callers wait now'), None),
            (PermissionError(errno.EACCES, 'Permission denied'), cannot('Permission denied'), None),
            (platchan.NoAnswer('x'), busy('it did not let the letter in within 1 s'), busy('it did not let the letter in within 1 s')),
            (platchan.NotOk('x'), None, None),
        ]
        for raised, on_sock, on_plain in rows:
            for unix, want in ((True, on_sock), (False, on_plain)):
                got = self.put(unix, raised)
                self.assertEqual(got and tuple(got), want, (raised, unix))
                self.assertEqual(self.seen, ('/proc/self/fd/7', 5 if unix else None))
        for unix in (True, False):
            self.assertRaises(OSError, self.put, unix, OSError(errno.EMFILE, 'Too many open files'))

    def test_real_full_queue_is_eagain(self):
        self.raw_unix('full.sock', backlog=0)
        first = self.keep(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        first.connect(self.at('full.sock'))
        fd = os.open(self.at('full.sock'), os.O_PATH)
        self.addCleanup(os.close, fd)
        t0 = time.monotonic()
        self.assertEqual(mailput.hand(fd, ['put'], b'', '/R', True).text, mailput.busy('/R', 'it lets no more callers wait now'))
        self.assertLess(time.monotonic() - t0, 2)


if __name__ == '__main__':
    unittest.main()
