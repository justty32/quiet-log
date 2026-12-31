# opens.py: how a plain file is opened on a posix system (the table and the check after the open), shared by the families "file" and "hold".
import errno
import os
import stat

OPEN = {      # how -> (the flags, the mode of the file object)
    'r': (os.O_RDONLY, 'rb'),
    'rw': (os.O_RDWR | os.O_CREAT, 'rb+'),
    'w': (os.O_WRONLY | os.O_CREAT, 'wb'),
    'a': (os.O_RDWR | os.O_APPEND | os.O_CREAT, 'ab+'),
    'add': (os.O_WRONLY | os.O_APPEND, 'ab'),
    'new': (os.O_WRONLY | os.O_CREAT | os.O_EXCL, 'wb'),
    'touch': (os.O_WRONLY | os.O_CREAT, 'wb'),
}


def open_one(path, how, follow, private, mode, dir_fd=None, blocking=False, exact=False, make=True):
    """path (in the folder dir_fd when given) -> an unbuffered binary file of a plain file, as platfile.open_plain says how,
    follow, private and mode. blocking: O_NONBLOCK is taken off once the kind is known. exact: the mode is set whatever the
    umask (0600 when private). make=False: a missing file is not made, whatever how says."""
    if how not in OPEN:
        raise ValueError('no way to open is named %r' % (how,))
    flags, kind = OPEN[how]
    flags |= os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC
    if not follow:
        flags |= os.O_NOFOLLOW
    if not make:
        flags &= ~os.O_CREAT
    fd = os.open(path, flags, 0o600 if private else mode, dir_fd=dir_fd)
    try:
        m = os.fstat(fd).st_mode
        if stat.S_ISDIR(m):
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), path)
        if not stat.S_ISREG(m):
            raise OSError(errno.EINVAL, 'not a plain file', path)
        if how == 'w':
            os.ftruncate(fd, 0)      # not O_TRUNC: only what is known to be a plain file is emptied
        if exact:
            os.fchmod(fd, 0o600 if private else mode)
        if blocking:
            os.set_blocking(fd, True)
        return os.fdopen(fd, kind, buffering=0)
    except BaseException:
        os.close(fd)
        raise
