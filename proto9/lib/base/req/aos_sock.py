# aos_sock: connecting to a sock ("sock" in aos-spec/base/req) with the check of a proc shut in; the two kinds themselves are in base/plat/platchan.
import os

import aos_box
import platchan

NotOk, NoAnswer = platchan.NotOk, platchan.NoAnswer      # the same classes: callers catch them by either name
UNIX_WAIT, TCP_WAIT = platchan.UNIX_WAIT, platchan.TCP_WAIT


def unix_addr(path, op):
    """platchan.unix_addr."""
    return platchan.unix_addr(path, op)


def addr_once(path, op):
    """platchan.addr_once."""
    return platchan.addr_once(path, op)


def pointer(p):
    """platchan.pointer."""
    return platchan.pointer(p)


def is_sock(p):
    """platchan.is_chan."""
    return platchan.is_chan(p)


def connect(path, wait=None):
    """A socket connected to the sock at path (for a pointer file: the token sent, "ok" read). Blocking, no timeout
    left on it. wait: as platchan.connect. Raises OSError (the caller's "cannot connect"), also when path is
    no sock (any more), and in a shut-in instance when it is not a socket of that instance (aos_box.sock_fd); NotOk (125)."""
    fd = aos_box.sock_fd(path)
    if fd is None:
        return platchan.connect(path, wait=wait)
    try:
        return platchan.connect('/proc/self/fd/%d' % fd, wait=wait, name=path)
    finally:
        os.close(fd)
