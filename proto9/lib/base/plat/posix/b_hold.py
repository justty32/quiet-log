# b_hold.py: the family "hold" on Linux: a folder held by an O_PATH descriptor, so that what was checked is what is used, as plathold says it.
import errno
import os
import stat

import plat

opens = plat.part('posix', 'opens')      # here, not at the first call: a running program must not load it from a swapped install

_KINDS = ((stat.S_ISDIR, 'dir'), (stat.S_ISREG, 'file'), (stat.S_ISLNK, 'link'), (stat.S_ISSOCK, 'sock'), (stat.S_ISFIFO, 'fifo'))
# No os.O_PATH outside a function: this file must load where os has no such flag.


def caps():
    return {plat.HELD: ''}


def _proc(fd):
    """The path the system gives for the very thing fd holds."""
    return '/proc/self/fd/%d' % fd


def _fd(target):
    return target if isinstance(target, int) else target.fileno()


def _name(target):
    """What errors call target (a Held, an open file or a descriptor): the name it was got by, else its real path now."""
    if isinstance(target, Held) and target._name is not None:
        return target._name
    try:
        return os.readlink(_proc(_fd(target)))
    except OSError:
        return None


def _named(target, e):
    """e, an OSError of a call that only had a descriptor number, as one that names target."""
    return OSError(e.errno, e.strerror, _name(target))


class Held:
    """A file system object held: what was checked (kind, link, stat) is what is used, however its name changes meanwhile.
    .kind: 'dir', 'file', 'link', 'sock', 'fifo' or 'other', of the thing itself; it never changes and may be kept.
    .link: the text of a link, None for what is no link. stat() is asked anew each time (let_me_in() changes the mode).
    close() may be called twice; "with" closes. After close() or detach() every method that uses the thing raises
    OSError(EBADF). Nothing closes a Held by itself (no __del__): a number closed late may be another file's.
    Close a Held before a folder ABOVE it is renamed; the folder itself may be renamed or removed while it is held.
    platfile.mine() and platfile.private_why() take a Held (it has fileno()). platfile.make_private() is not for a Held:
    give it an open file. Errors of its methods name it by the name it was got by."""

    def __init__(self, fd, name, read=False):
        """Takes fd over (it is closed when this fails). name: what errors call it, or None: its real path then."""
        self._fd, self._name, self._read = fd, name, read
        try:
            mode = os.fstat(fd).st_mode
            self.kind = next((kind for test, kind in _KINDS if test(mode)), 'other')
            self.link = os.readlink('', dir_fd=fd) if self.kind == 'link' else None
        except BaseException as e:
            self.close()
            if isinstance(e, OSError):
                raise OSError(e.errno, e.strerror, name) from None
            raise

    def fileno(self):
        """The descriptor held; it stays this object's."""
        if self._fd is None:
            raise OSError(errno.EBADF, os.strerror(errno.EBADF))
        return self._fd

    def detach(self):
        """The descriptor, which is the caller's to close from here on."""
        fd = self.fileno()
        self._fd = None
        return fd

    def close(self):
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)

    def __enter__(self):
        self.fileno()
        return self

    def __exit__(self, *_):
        self.close()

    def stat(self):
        """An os.stat_result of the thing held, of the link itself for a link."""
        return os.fstat(self.fileno())

    def mount(self):
        """A value that is equal for two things on one mount (a bind mount of one file system is its own)."""
        fd = self.fileno()
        try:
            with open('/proc/self/fdinfo/%d' % fd) as f:
                return next(line.split()[1] for line in f if line.startswith('mnt_id:'))
        except OSError as e:
            raise _named(self, e) from None

    def let_me_in(self):
        """A thing of this user that lacks one of r, w, x for the user gets all three; everything else is left as it is."""
        fd = self.fileno()
        st = os.fstat(fd)
        if st.st_uid == os.getuid() and st.st_mode & 0o700 != 0o700:
            try:
                os.chmod(_proc(fd), stat.S_IMODE(st.st_mode) | 0o700)      # the held thing itself, not a name
            except OSError as e:
                raise _named(self, e) from None


def hold(target, follow, any_kind, read):
    if isinstance(target, (str, bytes, os.PathLike)):
        flags = (os.O_RDONLY if read else os.O_PATH) | os.O_CLOEXEC
        if not any_kind:
            flags |= os.O_DIRECTORY
        if not follow:
            flags |= os.O_NOFOLLOW
        return Held(os.open(target, flags), target, read)
    name = target._name if isinstance(target, Held) else None
    given = _fd(target)
    if not any_kind and not stat.S_ISDIR(os.fstat(given).st_mode):
        raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), _name(target))
    if not read:
        return Held(os.dup(given), name)
    try:      # a dup of an O_PATH descriptor cannot be listed: the same folder is opened anew
        fd = os.open(_proc(given), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError as e:
        raise _named(target, e) from None
    return Held(fd, name, True)


def step(held, name, create, mode, folder, read):
    at = held.fileno()
    flags = (os.O_RDONLY if read else os.O_PATH) | os.O_NOFOLLOW | os.O_CLOEXEC
    if folder or read:
        flags |= os.O_DIRECTORY      # in the open itself: no look afterwards
    try:
        fd = os.open(name, flags, dir_fd=at)
    except FileNotFoundError:
        if not create:
            raise
        try:
            os.mkdir(name, mode, dir_fd=at)
        except FileExistsError:
            pass
        fd = os.open(name, flags, dir_fd=at)
    return Held(fd, name, read)


def stat_in(held, name):
    return os.stat(name, dir_fd=held.fileno(), follow_symlinks=False)


def open_in(held, name, how, private, mode, exact):
    return opens.open_one(name, how, False, private, mode, dir_fd=held.fileno(), blocking=True, exact=exact)


def open_held(target, how):
    at = _proc(_fd(target))
    try:      # follow: the path is the system's own link to the thing held; a held link still gives ELOOP
        return opens.open_one(at, how, True, False, 0o666, blocking=True, make=False)
    except OSError as e:
        if e.filename != at:
            raise
        raise _named(target, e) from None


def names_in(held, limit):
    fd = at = held.fileno()
    try:
        if not held._read:      # an O_PATH descriptor cannot be listed
            fd = os.open(_proc(at), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            if limit is None:
                return os.listdir(fd)
            names = []
            with os.scandir(fd) as found:
                for entry in found:
                    if len(names) >= limit:
                        break
                    names.append(entry.name)
            return names
        finally:
            if fd != at:
                os.close(fd)
    except OSError as e:
        if e.filename is None:
            raise
        raise _named(held, e) from None


def remove_in(held, name, folder):
    if folder:
        os.rmdir(name, dir_fd=held.fileno())
    else:
        os.unlink(name, dir_fd=held.fileno())


def move_in(a, name_a, b, name_b):
    os.rename(name_a, name_b, src_dir_fd=a.fileno(), dst_dir_fd=b.fileno())


def link_in(held, name, target):
    os.symlink(target, name, dir_fd=held.fileno())


def copy_mode(src, dst, times):
    st = os.fstat(_fd(src))
    if stat.S_ISLNK(st.st_mode):      # its mode says rwx for all: never to be given on
        raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), _name(src))
    fd = _fd(dst)
    if not isinstance(dst, Held):
        os.fchmod(fd, stat.S_IMODE(st.st_mode))
        if times:
            os.utime(fd, ns=(st.st_atime_ns, st.st_mtime_ns))
        return
    try:      # fchmod on an O_PATH descriptor is EBADF
        os.chmod(_proc(fd), stat.S_IMODE(st.st_mode))
        if times:
            os.utime(_proc(fd), ns=(st.st_atime_ns, st.st_mtime_ns))
    except OSError as e:
        raise _named(dst, e) from None


def real(target):
    return os.readlink(_proc(_fd(target)))


def path_of(held):
    return _proc(held.fileno())
