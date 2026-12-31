# platchan.py: the local channel ("sock" in aos-spec/base/req): listen on a sock, connect to one of either kind, watch the connection; the face of the family "chan".
import os
import re
import socket
import stat

import plat

POINTER = re.compile(rb'tcp 127\.0\.0\.1:([0-9]{1,5}) (\S+)\n?')
UNIX_WAIT = 5      # seconds for connect() to a unix socket (a refused one fails at once)
TCP_WAIT = 1       # "cannot connect": a killed side's old port may never refuse; wait at most 1 s


class NotOk(Exception):
    """A pointer file's port did not say "ok" to the token: the caller's "incomplete reply" (125), not "cannot connect". No OSError."""


class NoAnswer(NotOk):
    """Someone took the connection at a pointer file's port and said nothing in time: somebody is there, most likely busy."""


def unix_addr(path, op):
    """op(address) for the path of a socket file (op binds or connects a socket) -> what op gives. A path too long for an
    address goes another way, and an EINTR tries again. Raises what op raises, and OSError; plat.NotHere without a backend."""
    return plat.backend('chan').unix_addr(path, op)


def addr_once(path, op):
    """As unix_addr, without trying again after an InterruptedError."""
    return plat.backend('chan').addr_once(path, op)


def pointer(p):
    """(port, token) when p is a plain file holding just the pointer line, else None (a plain file on a sock's name
    with anything else in it is no sock). port: int; token: bytes. Only plain files are opened: a FIFO is never read here.
    Never raises OSError."""
    try:
        return _read_pointer(p)
    except OSError:
        return None


def _read_pointer(p):
    """pointer(p), with the OSError of the look or the reading let out: connect tells them apart."""
    if not stat.S_ISREG(os.stat(p).st_mode):
        return None
    with open(p, 'rb') as f:
        b = f.read(512)
    m = POINTER.fullmatch(b)
    if not m or not 0 < int(m.group(1)) < 65536:
        return None
    return int(m.group(1)), m.group(2)


def _is_socket(p):
    try:
        return stat.S_ISSOCK(os.stat(p).st_mode)
    except OSError:
        return False


def is_chan(path):
    """path is a sock of either kind, a socket file or a pointer file -> bool. Never raises OSError."""
    return _is_socket(path) or pointer(path) is not None


def connect(path, wait=None, name=None):
    """A socket connected to the sock at path (for a pointer file: the token sent, "ok" read). Blocking, no time limit left
    on it. wait: seconds for connecting, and for the "ok"; None: UNIX_WAIT for a socket file, TCP_WAIT for a pointer file.
    name: what an error calls path (None: path). A caller ends its input with shutdown(SHUT_WR); closing without it means:
    given up.
    FileNotFoundError and ConnectionRefusedError: surely nobody is there ("is no longer a sock" is the first when the look at
    path said so). Any other OSError: cannot tell (TimeoutError "no answer within N s"; BlockingIOError: the queue of callers
    is full; a plain file that could not be read for another reason than
    permission, "is no longer a sock"). NoAnswer: somebody is there. NotOk: something else has the port."""
    name = path if name is None else name
    mode, gone = None, False
    try:
        mode = os.stat(path).st_mode
    except FileNotFoundError:
        gone = True
    except OSError:
        pass
    if mode is not None and stat.S_ISSOCK(mode):
        return plat.backend('chan').connect_file(path, UNIX_WAIT if wait is None else wait)
    ptr, unread = None, mode is None
    if mode is not None:
        try:
            ptr = _read_pointer(path)
        except PermissionError:
            pass      # os.access decides, below
        except FileNotFoundError:
            gone = True
        except OSError:      # no free descriptor, a bad disk: it may be a pointer file
            unread = True
    if ptr is None:
        # what this user may not write, the system refuses with PermissionError: cannot tell
        sure = gone or (not unread and os.access(path, os.W_OK))
        raise (FileNotFoundError if sure else OSError)(f'{name} is no longer a sock')
    return _dial(ptr, TCP_WAIT if wait is None else wait)


def _dial(ptr, wait):
    c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        c.settimeout(wait)
        try:
            plat.backend('chan').dial_options(c)
        except plat.NotHere:
            pass
        try:
            c.connect(('127.0.0.1', ptr[0]))
        except socket.timeout:
            raise TimeoutError(f'no answer within {wait:g} s')
        _hello(c, ptr[1], wait)
        c.settimeout(None)
    except BaseException:
        c.close()
        raise
    return c


def _hello(c, token, wait):
    """After connecting through a pointer file: send the token line, then one line "ok" must come back within wait
    ("sock" in aos-spec/base/req). Anything else, or nothing: NotOk (the caller's 125: a reused port, or a wrong token, which
    the other side answers by closing). Read a byte at a time: no frame is eaten."""
    got = b''
    try:
        c.settimeout(wait)
        c.sendall(token + b'\n')
        while not got.endswith(b'\n') and len(got) < 8:
            b = c.recv(1)
            if not b:
                break
            got += b
    except socket.timeout as e:
        raise NoAnswer(f'no "ok" within {wait:g} s after the token ({e})')
    except OSError as e:
        raise NotOk(f'no "ok" within {wait:g} s after the token ({e})')
    if got != b'ok\n':
        raise NotOk(f'it answered the token with {got!r}, not "ok"' if got else 'it closed without saying "ok" to the token')


def listen(path):
    """Serve path as a sock -> a listener; a leftover at path is replaced. listener.accept() -> the connected socket of the next
    caller: one that has shown it may call (one that has not does not hold up the next); OSError once closed, also when it
    was waiting. listener.close() takes no more calls and takes the file away (it may be called again); listener.closed:
    True once close() was called. Raises what removing the leftover, binding and listening raise (OSError)."""
    return plat.backend('chan').listen(path)


def caller(conn):
    """The pid at the other end of conn (what accept gave) -> int, 0 when the system names none, or None when it cannot be
    told. The pid may be gone by now, or be a relay's. Never raises OSError."""
    try:
        return plat.backend('chan').caller(conn)
    except OSError:
        return None


def hung_up(conn):
    """Has the other end of conn closed the whole connection (not just its writing half)? -> True, False, or None when it
    cannot be told; None also where a caller that ended its input cannot be told from one that waits. conn: what accept gave,
    or on posix also a descriptor; a backend may need the very object accept gave. Does not wait. OSError, ValueError (conn
    is closed) and AttributeError (conn has no fileno) come through: each caller has its own default."""
    return plat.backend('chan').hung_up(conn)


def wait_hung_up(conn, seconds=None):
    """Wait for the other end of conn to hang up -> True when it has, else False. It returns when the caller has hung up,
    when our side closes, or when the time is over; how it waits is the backend's matter. Where the caller cannot be named,
    only when our side closes or the time is over. seconds: None for no limit. conn: what accept gave, or on posix also a
    descriptor; a backend may need the very object accept gave. Raises OSError, ValueError (conn is closed)."""
    return plat.backend('chan').wait_hung_up(conn, seconds)


def comes(conn, seconds):
    """Is there something to read on conn within seconds -> bool: bytes, the end of the input, or a hang-up. conn: what accept
    gave. OSError and ValueError (conn is closed) come through."""
    return plat.backend('chan').comes(conn, seconds)


def input_ended(conn):
    """Has the other end of conn ended its input (shut its writing half, or closed), also when bytes of it are still unread
    -> bool. Does not wait. conn: what accept gave. OSError and ValueError (conn is closed) come through."""
    return plat.backend('chan').input_ended(conn)


def give_up(conn):
    """Give up a connection that connect made, when whoever we pass a request on for is gone: the other side must not take
    what it got for the whole input. A thread waiting in conn.recv wakes; conn may be closed again afterwards. Raises OSError
    (the other side is gone already)."""
    try:
        plat.backend('chan').give_up(conn)
    except plat.NotHere:
        conn.shutdown(socket.SHUT_RDWR)
