# b_file.py: the family "file" on a posix system: replace, remove, flock, links, owner and mode, plain opens, as platfile says them.
import errno
import fcntl
import os
import stat

import plat

opens = plat.part('posix', 'opens')      # here, not at the first call: a running program must not load it from a swapped install


def caps():
    """Both kinds of link are here; fifo is not built yet."""
    return {plat.LINK_DIR: '', plat.LINK_FILE: ''}


def replace(new, path):
    os.replace(new, path)


def remove(path):
    os.remove(path)


class Lock:
    """A held flock; release(), also by "with". A Lock that is only dropped changes nothing."""

    def __init__(self, fd, own):
        self._fd, self._own = fd, own      # own: lock() opened it, so release() closes it

    def release(self):
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            if self._own:
                os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.release()


def lock(target, shared, wait, mode, follow):
    how = (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | (0 if wait else fcntl.LOCK_NB)
    own = isinstance(target, (str, bytes, os.PathLike))
    if own:
        flags = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC
        if not follow:
            flags |= os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(target, flags, mode)
    else:
        fd = target
    held = False
    try:
        fcntl.flock(fd, how)
        held = True
    except BlockingIOError:
        return None
    finally:
        if own and not held:
            os.close(fd)
    return Lock(fd, own)


def make_link(target, path):
    os.symlink(target, path)


def read_link(path):
    try:
        return os.readlink(path)
    except OSError as e:
        if e.errno != errno.EINVAL:
            raise
    return None


def is_link(path):
    return os.path.islink(path)


def _open_one(target):
    """A descriptor or an open file, not a path."""
    return isinstance(target, int) or hasattr(target, 'fileno')


def _fd(target):
    return target if isinstance(target, int) else target.fileno()


def make_private(target):
    by_fd = _open_one(target)
    st = os.fstat(_fd(target)) if by_fd else os.lstat(target)
    if stat.S_ISLNK(st.st_mode):
        raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), os.fspath(target))
    mode = 0o700 if stat.S_ISDIR(st.st_mode) else 0o600
    if by_fd:
        os.fchmod(_fd(target), mode)
    elif stat.S_IMODE(st.st_mode) != mode:
        os.chmod(target, mode)      # a link put here since the lstat is followed: Linux has no chmod that refuses one


def private_why(target, strict, owner, follow):
    if _open_one(target):
        st = os.fstat(_fd(target))
    else:
        st = os.stat(target) if follow else os.lstat(target)
    if owner and st.st_uid != os.getuid():
        return 'owner uid %d' % st.st_uid
    if st.st_mode & (0o077 if strict else 0o022):
        return 'mode %o' % (st.st_mode & 0o777)
    return ''


def mine(target):
    st = os.fstat(_fd(target)) if _open_one(target) else os.lstat(target)
    return st.st_uid == os.getuid()


def user_tag():
    return str(os.getuid())


def open_plain(path, how, follow, private, mode):
    return opens.open_one(path, how, follow, private, mode)
