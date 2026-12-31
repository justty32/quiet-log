#!/usr/bin/env python3
# chan_win.py: the Windows backend of the family "chan", asked by itself: listener and pointer file, token, caller, hanging up, giving up.
import os, re, socket, subprocess, sys, threading, time, unittest

sys.dont_write_bytecode = True
from file import Case, PLAT, only  # noqa: E402  (test/plat/file.py; it puts lib/ on the path)
import plat  # noqa: E402
import platchan  # noqa: E402
import platfile  # noqa: E402

LINE = re.compile(rb'tcp 127\.0\.0\.1:([0-9]{1,5}) (\S+)\n')
DIAL = '''import re, socket, sys, os, time
sys.dont_write_bytecode = True
sys.path.insert(0, %r)
import plat
b = plat.backend('chan')
def dial(path, token=None, ok=True):
    with open(path, 'rb') as f:
        port, own = re.fullmatch(rb'tcp 127.0.0.1:([0-9]+) (.*)\\n', f.read()).groups()
    c = socket.socket()
    b.dial_options(c)
    c.settimeout(3)
    c.connect(('127.0.0.1', int(port)))
    c.sendall((own if token is None else token) + b'\\n')
    if ok:
        assert c.recv(3) == b'ok\\n'
    return c
''' % PLAT
exec(DIAL.replace('import re, socket, sys, os, time\n', ''))


class Everywhere(unittest.TestCase):
    def test_it_loads_and_answers_for_its_names(self):
        said = plat._load(os.path.join(plat.HERE, 'win', 'b_chan.py'), 'plat_win_chan').caps()
        self.assertEqual(sorted(said), sorted(plat._names('chan')))


@only(plat.WINDOWS)
class Chan(Case):
    def setUp(self):
        super().setUp()
        self.b = plat.backend('chan')
        self.at = os.path.join(self.d, '.sock')
        self.kept = []
        self.l = self.listen(self.at)

    def listen(self, path):
        x = self.b.listen(path)
        self.addCleanup(x.close)
        return x

    def keep(self, thing):
        self.addCleanup(thing.close)
        return thing

    def pair(self, path=None, l=None):
        """(the caller's socket, what accept gives)"""
        got = []
        t = threading.Thread(target=lambda: got.append((l or self.l).accept()), daemon=True)
        t.start()
        c = dial(path or self.at)
        t.join(3)
        for x in (c, got[0]):
            self.addCleanup(x.close)
        return c, got[0]

    def other(self, code):
        p = subprocess.Popen([sys.executable, '-c', DIAL + 'c = dial(%r)\n' % self.at + code], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(self.end, p)
        s = self.l.accept()
        self.addCleanup(s.close)
        return p, s

    def test_the_file(self):
        with open(self.at, 'rb') as f:
            self.assertTrue(LINE.fullmatch(f.read()))
        self.assertEqual(platfile.private_why(self.at), '')
        self.assertEqual(os.listdir(self.d), ['.sock'])

    def test_a_call_and_its_answer(self):
        c, s = self.pair()
        c.sendall(b'in' * 40000)
        c.shutdown(socket.SHUT_WR)
        with s.makefile('rb') as f:
            self.assertEqual(len(f.read()), 80000)
        self.assertIsNone(self.b.hung_up(s))      # it has ended its input and waits: Windows cannot tell
        s.sendall(b'out' * 1000000)
        s.close()
        with c.makefile('rb') as f:
            self.assertEqual(len(f.read()), 3000000)

    def test_a_long_path(self):
        d = os.path.join(self.d, *['a folder with a long name, 中文 %d' % i for i in range(9)])
        os.makedirs('\\\\?\\' + d)
        self.addCleanup(lambda: __import__('shutil').rmtree('\\\\?\\' + os.path.join(self.d, 'a folder with a long name, 中文 0')))
        at = os.path.join(d, '.sock')
        self.assertGreater(len(at), 260)
        try:
            l = self.listen(at)
        except OSError as e:
            self.skipTest('paths over 260 characters are off on this machine: %s' % e)
        self.pair(at, l)

    def test_a_second_listener_and_a_leftover(self):
        old, new = self.l, self.listen(self.at)
        self.pair(l=new)
        old.close()      # the file is not its own any more
        self.pair(l=new)
        new.close()
        self.assertFalse(os.path.exists(self.at))
        self.write('.sock', 'tcp 127.0.0.1:1 left\n')
        self.pair(l=self.listen(self.at))

    def test_closing(self):
        said = []

        def wait():
            try:
                self.l.accept()
            except OSError as e:
                said.append(e)
        t = threading.Thread(target=wait, daemon=True)
        t.start()
        time.sleep(0.2)
        with open(self.at, 'rb') as f:
            port = int(LINE.fullmatch(f.read()).group(1))
        self.l.close()
        t.join(2)
        self.assertEqual(len(said), 1)
        self.assertRaises(OSError, self.l.accept)
        c = socket.socket()
        self.b.dial_options(c)
        t0 = time.monotonic()
        self.assertRaises(ConnectionRefusedError, c.connect, ('127.0.0.1', port))
        self.assertLess(time.monotonic() - t0, 0.5)
        c.close()
        self.write('.sock', 'of another')
        self.l.close()
        self.assertEqual(self.read(self.at), 'of another')

    def test_a_wrong_token_and_silent_callers(self):
        quiet = [dial(self.at, b'', False) if i % 2 else socket.create_connection(dial_port(self.at)) for i in range(20)]
        wrong = dial(self.at, b'0' * 32, False)
        long_ = dial(self.at, b'0' * 500, False)
        t0 = time.monotonic()
        self.pair()
        self.assertLess(time.monotonic() - t0, 1)
        for c in (wrong, long_, quiet[1]):
            c.settimeout(3)
            try:
                self.assertEqual(c.recv(9), b'')
            except ConnectionError:
                pass
        for c in quiet + [wrong, long_]:
            c.close()

    def test_64_callers_at_once(self):
        got, done = [], []
        threading.Thread(target=lambda: [got.append(self.l.accept()) for _ in range(64)], daemon=True).start()

        def call():
            c = dial(self.at)
            done.append(c)
        ts = [threading.Thread(target=call) for _ in range(64)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        end = time.monotonic() + 3
        while len(got) < 64 and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual((len(got), len(done)), (64, 64))
        for c in got + done:
            c.close()

    def test_nothing_after_the_token_is_eaten(self):
        with open(self.at, 'rb') as f:
            token = LINE.fullmatch(f.read()).group(2)
        c = dial(self.at, token + b'\nat once', False)
        s = self.l.accept()
        self.assertEqual(s.recv(99), b'at once\n')
        s.close()
        c.close()

    def test_caller(self):
        c, s = self.pair()
        self.assertEqual(self.b.caller(s), os.getpid())
        p, s2 = self.other('time.sleep(9)')
        self.assertEqual(self.b.caller(s2), p.pid)
        s2.close()

    def test_hung_up(self):
        for how, code, want in (('is there', 'time.sleep(9)', False), ('ended its input', 'c.shutdown(1); time.sleep(9)', None),
                                ('closed', 'c.close(); time.sleep(9)', True), ('left', 'os._exit(0)', True),
                                ('ended its input, then left', 'c.shutdown(1); time.sleep(.1); os._exit(0)', True),
                                ('ended its input, then closed, and lives on: Windows sends nothing', 'c.shutdown(1); time.sleep(.1); c.close(); time.sleep(9)', None)):
            with self.subTest(how):
                p, s = self.other(code)
                time.sleep(0.5)
                self.assertIs(self.b.hung_up(s), want)
                self.assertIs(self.b.wait_hung_up(s, 0), bool(want))
                s.close()
                p.kill()

    def test_waiting_for_it(self):
        p, s = self.other('c.shutdown(1); sys.stdin.readline()')
        self.assertFalse(self.b.wait_hung_up(s, 0.3))
        t0 = time.monotonic()
        threading.Timer(0.3, p.kill).start()
        self.assertTrue(self.b.wait_hung_up(s, 5))
        self.assertLess(time.monotonic() - t0, 1)
        c, s2 = self.pair()
        threading.Timer(0.3, s2.close).start()
        t0 = time.monotonic()
        self.assertFalse(platchan.wait_hung_up(s2, 5))      # our side closed
        self.assertLess(time.monotonic() - t0, 1)
        self.assertRaises(ValueError, platchan.wait_hung_up, s2)
        c, s3 = self.pair()
        threading.Timer(0.3, s3.shutdown, (socket.SHUT_RDWR,)).start()      # as aos_serve does at the end of a call
        self.assertTrue(platchan.wait_hung_up(s3, 5))

    def test_input(self):
        c, s = self.pair()
        t0 = time.monotonic()
        self.assertFalse(platchan.comes(s, 0.1))
        self.assertGreaterEqual(time.monotonic() - t0, 0.09)
        c.sendall(b'unread')
        self.assertEqual((platchan.comes(s, 5), platchan.input_ended(s)), (True, False))
        c.shutdown(socket.SHUT_WR)
        time.sleep(0.05)
        self.assertTrue(platchan.input_ended(s))      # though there is something to read
        self.assertEqual(s.recv(10), b'unread')
        self.assertEqual((platchan.comes(s, 5), platchan.input_ended(s)), (True, True))
        c, s = self.pair()
        c.close()
        time.sleep(0.05)
        self.assertTrue(platchan.input_ended(s))
        s.close()
        for f in (platchan.input_ended, lambda x: platchan.comes(x, 0)):
            self.assertRaises(ValueError, f, s)

    def test_through_the_face(self):
        got = []
        t = threading.Thread(target=lambda: got.append(self.l.accept()), daemon=True)      # who says "ok" is accept
        t.start()
        c = self.keep(platchan.connect(self.at))
        t.join(3)
        s = self.keep(got[0])
        self.assertTrue(platchan.is_chan(self.at))
        self.assertEqual((c.gettimeout(), platchan.caller(s), platchan.hung_up(s)), (None, os.getpid(), False))
        platchan.give_up(c)
        time.sleep(0.05)
        self.assertTrue(platchan.hung_up(s))
        self.l.close()
        self.assertRaises(FileNotFoundError, platchan.connect, self.at)

    def test_half_an_input(self):
        for how, code in (('closes', 'c.close(); time.sleep(9)'), ('leaves', 'os._exit(0)'), ('gives up', 'b.give_up(c); b.give_up(c); time.sleep(9)')):
            with self.subTest(how):
                p, s = self.other('c.sendall(b"half" * 20000); time.sleep(.2); ' + code)
                s.settimeout(5)
                with self.assertRaises(ConnectionResetError):
                    while s.recv(65536):
                        pass
                s.close()
                p.kill()

    def test_giving_up_wakes_the_reader(self):
        c, s = self.pair()
        c.settimeout(None)
        said = []

        def read():
            try:
                said.append(c.recv(9))
            except OSError as e:
                said.append(e)
        t = threading.Thread(target=read, daemon=True)
        t.start()
        time.sleep(0.2)
        self.b.give_up(c)
        t.join(2)
        self.assertEqual(len(said), 1)
        self.assertTrue(said[0] == b'' or isinstance(said[0], OSError))


def dial_port(path):
    with open(path, 'rb') as f:
        return '127.0.0.1', int(LINE.fullmatch(f.read()).group(1))


if __name__ == '__main__':
    unittest.main()
