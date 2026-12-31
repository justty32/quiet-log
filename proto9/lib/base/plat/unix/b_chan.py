# b_chan.py: the family "chan" on a unix system: socket files (AF_UNIX), who is calling (SO_PEERCRED), hang-ups (poll).
import os
import select
import socket
import struct

import plat

POLLRDHUP = getattr(select, 'POLLRDHUP', 0x2000)     # the other end shut its writing half (Linux; Python names it from 3.13 on)


def caps():
    """The pid of a caller can be asked (SO_PEERCRED)."""
    return {plat.CALLER: ''}


def unix_addr(path, op):
    """op(addr) for a unix socket path (bind or connect). An AF_UNIX path holds at most 107 bytes, and roots nest
    (K/kernel/procs/<id>/kernel/procs/<id>/...); a longer one goes through /proc/self/fd/<the folder's fd>/<name> (Linux).
    A signal caught while it binds (EINTR: Python does not retry bind) tries again (a SIGTERM to an agent starting up)."""
    while True:
        try:
            return addr_once(path, op)
        except InterruptedError:
            continue


def addr_once(path, op):
    """One try of unix_addr."""
    if len(path.encode()) < 100:
        return op(path)
    fd = os.open(os.path.dirname(path) or '.', os.O_RDONLY | os.O_DIRECTORY)
    try:
        return op(f'/proc/self/fd/{fd}/{os.path.basename(path)}')
    finally:
        os.close(fd)


class Listener:
    """A listening socket file at .path."""

    def __init__(self, path, sock):
        """path: where the file is; sock: the listening socket."""
        self.path, self._sock = path, sock

    def accept(self):
        """-> the connected socket of the next caller; OSError once closed."""
        return self._sock.accept()[0]

    @property
    def closed(self):
        """True once the descriptor is closed (not when only shut down)."""
        return self._sock.fileno() < 0

    def close(self):
        """Shut down (a waiting accept wakes), close, remove the file; each of them may have been done."""
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._sock.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass


def listen(path):
    """A Listener on the socket file path; a file that is there is removed first."""
    if os.path.lexists(path):
        os.unlink(path)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    unix_addr(path, s.bind)
    s.listen(64)
    return Listener(path, s)


def connect_file(path, wait):
    """A socket connected to the socket file path within wait seconds, with no time limit left on it."""
    c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    c.settimeout(wait)
    try:
        unix_addr(path, c.connect)
    except socket.timeout:
        c.close()
        raise TimeoutError(f'no answer within {wait:g} s')
    except OSError:
        c.close()
        raise
    c.settimeout(None)
    return c


def dial_options(c):
    """Set on a TCP socket before it is connected: closing it resets the connection, so that an input cut off is not taken
    for a whole one (SO_LINGER on, 0 s)."""
    c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))


def caller(conn):
    """The pid of the other end as SO_PEERCRED says it (0: of another pid namespace), or None."""
    try:
        return struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i')))[0]
    except (OSError, struct.error):
        return None


def _polled(conn, events, ms):
    p = select.poll()
    p.register(conn if isinstance(conn, int) else conn.fileno(), events)
    return sum(m for _, m in p.poll(ms))


def _hang_up(conn, ms):
    return bool(_polled(conn, select.POLLHUP | select.POLLERR, ms) & (select.POLLHUP | select.POLLERR))


def hung_up(conn):
    """POLLHUP or POLLERR now (a unix socket shows POLLHUP only when both halves are shut)."""
    return _hang_up(conn, 0)


def wait_hung_up(conn, seconds):
    """One poll, no loop round it: a descriptor closed meanwhile (POLLNVAL) comes back at once, False."""
    return _hang_up(conn, None if seconds is None else int(seconds * 1000))


def comes(conn, seconds):
    return bool(_polled(conn, select.POLLIN, int(seconds * 1000)))


def input_ended(conn):
    return bool(_polled(conn, POLLRDHUP, 0))


def give_up(conn):
    """A unix socket: shut both halves. TCP: shut the reading half (a thread in recv wakes), then close, which resets."""
    if conn.family == socket.AF_UNIX:
        conn.shutdown(socket.SHUT_RDWR)
        return
    try:
        conn.shutdown(socket.SHUT_RD)
    finally:
        conn.close()
