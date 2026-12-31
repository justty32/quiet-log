# b_chan.py: the family "chan" on Windows: a listener on 127.0.0.1 behind a pointer file, and who is at the other end, as platchan says them.
import ctypes
import errno
import functools
import hmac
import os
import secrets
import select
import socket
import struct
import threading
import time

import plat
import platfile

TOKEN_WAIT = 10       # s a caller has to show the token
TOKEN_MAX = 100       # bytes of its line
UNSHOWN = 200         # callers that have not shown theirs; one more, and the oldest is dropped (select takes 512)
LOOK = 0.1            # s between two looks at a connection somebody waits on
QUICK = 0x98000011    # SIO_TCP_INITIAL_RTO
INFO, CLOSED, CLOSE_WAIT = 0xD8000027, 0, 7      # SIO_TCP_INFO, and of its states: reset, and "the other end has ended its half"


def caps():
    """caller: also here None is a normal answer: a caller in WSL has no pid here, and in a box the system does not tell."""
    return {plat.CALLER: ''}


def _s():
    return plat.part('win', 'sys32')


# ----- the listener -----

class Listener:
    """accept() gives a caller that has shown the token and has its "ok"; those that have not are watched beside the listener."""

    def __init__(self, path):
        self.path, self.token, self.closed = os.path.abspath(path), secrets.token_hex(16).encode(), False
        self._unshown = {}      # socket -> [what came of its line, until when]
        self._lock = threading.Lock()
        self._sock = socket.socket()
        try:
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self._sock.bind(('127.0.0.1', 0))
            self._sock.listen(64)
            self._sock.setblocking(False)
            self._line = b'tcp 127.0.0.1:%d %s\n' % (self._sock.getsockname()[1], self.token)
            self._write()
        except BaseException:
            self._sock.close()
            raise

    def _write(self):
        new = '%s.%s' % (self.path, secrets.token_hex(4))
        try:
            with platfile.open_plain(new, 'new', private=True) as f:
                f.write(self._line)
            platfile.replace(new, self.path)
        except BaseException:
            try:
                os.unlink(new)
            except OSError:
                pass
            raise

    def accept(self):
        with self._lock:      # one at a time: the callers in _unshown are its own
            while True:
                if self.closed:
                    raise OSError(errno.EBADF, 'the listener is closed')
                now = time.monotonic()
                for c in [c for c, (_, end) in self._unshown.items() if end <= now]:
                    self._drop(c)
                ends = [end for _, end in self._unshown.values()]
                try:
                    ready = select.select([self._sock, *self._unshown], [], [], min(ends) - now if ends else None)[0]
                except (OSError, ValueError):      # closed meanwhile, or the select would come back at once for ever: said by the next lines
                    if self.closed:
                        continue
                    raise
                for c in ready:
                    if c is self._sock:
                        self._take()
                    elif self._shown(c):
                        del self._unshown[c]
                        return Conn(c)

    def _take(self):
        try:
            c = self._sock.accept()[0]
        except (BlockingIOError, ConnectionError):      # it went away again
            return
        except OSError:      # the listener is closed, or the system has no room now
            time.sleep(0.05)
            return
        c.setblocking(False)
        if len(self._unshown) >= UNSHOWN:
            self._drop(next(iter(self._unshown)))
        self._unshown[c] = [b'', time.monotonic() + TOKEN_WAIT]

    def _drop(self, c):
        self._unshown.pop(c, None)
        c.close()

    def _shown(self, c):
        """Has it shown the token? Read a byte at a time, so nothing after the line is eaten. A wrong one is closed without a word."""
        got = self._unshown[c]
        try:
            while not got[0].endswith(b'\n'):
                b = c.recv(1)
                if not b or len(got[0]) >= TOKEN_MAX:
                    self._drop(c)
                    return False
                got[0] += b
            if hmac.compare_digest(got[0].rstrip(b'\r\n'), self.token):
                c.sendall(b'ok\n')
                return True
        except BlockingIOError:
            return False
        except OSError:
            pass
        self._drop(c)
        return False

    def close(self):
        """The file first, and only when it is still this listener's; accept() ends with an OSError."""
        try:
            with platfile.open_plain(self.path) as f:
                own = f.read(len(self._line) + 1) == self._line
            if own:
                platfile.remove(self.path)
        except OSError:
            pass
        self.closed = True
        self._sock.close()
        with self._lock:
            for c in list(self._unshown):
                self._drop(c)


def listen(path):
    return Listener(path)


# ----- a connection -----

class _Caller:
    """The process at the other end, open as long as this is held: its pid cannot become another's."""

    def __init__(self, conn):
        self.pid, self.h, self._close = _pid_of(conn), None, _s().k.CloseHandle
        if self.pid:
            self.h = _s().k.OpenProcess(_s().SYNC | _s().LOOK, False, self.pid)

    def ended(self):
        return bool(self.h) and _s().ended(self.h)

    def __del__(self):
        if self.h:
            self._close(self.h)


class Conn(socket.socket):
    """What accept() gives: a socket that knows its caller."""

    def __init__(self, c):
        self.aos_caller, self.aos_shut = _Caller(c), set()
        super().__init__(c.family, c.type, c.proto, fileno=c.detach())
        self.setblocking(True)

    def shutdown(self, how):
        """Kept in mind for hung_up: Windows does not show it on a connection that is quiet."""
        super().shutdown(how)
        self.aos_shut |= {how} if how != socket.SHUT_RDWR else {socket.SHUT_RD, socket.SHUT_WR}


def _pid_of(c):
    """From the system's table of connections: the owner of the end that is our other end. None when it does not tell."""
    try:
        there, here = c.getpeername(), c.getsockname()
        table = ctypes.WinDLL('iphlpapi').GetExtendedTcpTable
        size = ctypes.c_uint32(1 << 16)
        while True:
            b = ctypes.create_string_buffer(size.value)
            said = table(b, ctypes.byref(size), False, socket.AF_INET, 4, 0)      # 4: connections, each with its owner
            if said != 122:      # 122: more than fits; size says how much
                break
            size.value += 1 << 12
        if said:
            return None
        ends = [struct.pack('4sH2x', socket.inet_aton(a), socket.htons(p)) for a, p in (there, here)]
        for i in range(struct.unpack_from('I', b)[0]):
            _, one, other, pid = struct.unpack_from('I8s8sI', b, 4 + 24 * i)
            if [one[:6], other[:6]] == [e[:6] for e in ends]:
                return pid or None
    except (OSError, ValueError):
        pass
    return None


def caller(conn):
    known = getattr(conn, 'aos_caller', None)
    return known.pid if known else _pid_of(conn)


def hung_up(conn):
    """A caller that has ended its input and one that is gone look alike, unless it left with a reset (dial_options) or its process ended."""
    known = getattr(conn, 'aos_caller', None)
    gone = bool(known) and known.ended() or len(getattr(conn, 'aos_shut', ())) == 2      # both halves shut on our side: over too
    if not select.select([conn], [], [], 0)[0]:
        return gone
    try:
        more = conn.recv(1, socket.MSG_PEEK)
    except ConnectionError:
        return True
    except BlockingIOError:      # another thread has read it
        return gone
    return gone or (False if more else None)


def wait_hung_up(conn, seconds=None):
    """In short looks: Windows gives no event for it that leaves the socket as it is."""
    end = None if seconds is None else time.monotonic() + seconds
    known = getattr(conn, 'aos_caller', None)
    if hung_up(conn):      # closed here before: ValueError
        return True
    while True:
        try:
            if hung_up(conn):
                return True
        except (OSError, ValueError):      # closed here meanwhile
            return False
        left = LOOK if end is None else min(LOOK, end - time.monotonic())
        if left <= 0:
            return False
        if known and known.h:
            _s().k.WaitForSingleObject(known.h, int(left * 1000))
        else:
            time.sleep(left)


def comes(conn, seconds):
    return bool(select.select([conn], [], [], seconds)[0])


def input_ended(conn):
    """From the state of the connection, so bytes that are still unread do not hide it."""
    said, n = ctypes.create_string_buffer(136), ctypes.c_uint32()      # the first number is the state
    if conn.fileno() < 0:
        raise ValueError('the connection is closed')
    if _ioctl()(conn.fileno(), INFO, ctypes.byref(ctypes.c_uint32(0)), 4, said, len(said), ctypes.byref(n), None, None):
        raise ctypes.WinError(ctypes.get_last_error())
    return struct.unpack_from('I', said)[0] in (CLOSED, CLOSE_WAIT)


# ----- the caller's side -----

@functools.lru_cache(None)
def _ioctl():
    f = ctypes.WinDLL('ws2_32', use_last_error=True).WSAIoctl
    f.argtypes = [ctypes.c_size_t, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
                  ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    return f


def dial_options(c):
    """Before connect: closing without shutdown(SHUT_WR) is a reset, never an end; a port nobody listens on refuses at once, not after 2 s."""
    c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('hh', 1, 0))
    once, n = ctypes.create_string_buffer(struct.pack('HBx', 0xFFFF, 0xFE), 4), ctypes.c_uint32()      # the usual time, no second try
    _ioctl()(c.fileno(), QUICK, once, 4, None, 0, ctypes.byref(n), None, None)      # refused: only slower


def give_up(conn):
    """The other side sees a reset; whoever waits in recv here wakes. Closing again does no harm."""
    try:
        conn.shutdown(socket.SHUT_RD)
    except OSError:
        pass
    conn.close()
