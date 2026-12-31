# b_file.py: the family "file" on Windows: replace, remove, LockFileEx, links and junctions, access lists, plain opens, as platfile says them.
import ctypes
import errno
import msvcrt
import os
import stat
import tempfile
import time
from ctypes import wintypes as W

import plat

WAIT = 2.0            # s: replace and remove try again so long while another program has the file open
HELD = 32             # sharing violation
IN_USE = (5, HELD)    # access denied, sharing violation: how Windows says that a file is held open
LOCKED = 33           # lock violation
REFUSED = (0xC0000022, 0xC00000BA)      # the inner status of an access denied that stays: no right to it, a folder. Else it is being removed
READ, WRITE = 0x80000000, 0x40000000         # GENERIC_READ, GENERIC_WRITE
RIGHTS_RW = READ | WRITE
APPEND = 0x4 | 0x80 | 0x100 | 0x20000 | 0x100000      # GENERIC_WRITE without the right to write elsewhere than at the end
DELETE = 0x10000
READ_LIST, WRITE_LIST = 0x20000, 0x40000     # rights to read the owner and the access list, and to set the list
READ_ATTRIBUTES, WRITE_ATTRIBUTES = 0x80, 0x100
SHARE_ALL = 7                                # others may read, write, and rename or remove it while it is open here
CREATE_NEW, OPEN_EXISTING, OPEN_ALWAYS = 1, 3, 4
ON_DISK = 1                                  # type of a handle: a file or folder, no device and no pipe
AS_FOLDER, NOT_THROUGH = 0x02000000, 0x00200000      # flags: a folder can be opened; a link itself, not what it leads to
BASIC_INFO, RENAME_INFO_EX, TAG_INFO = 0, 22, 9      # classes of file information
RENAME = 0x1 | 0x2 | 0x40                    # over an old one | its name goes at once, also when it is open | read-only or not
NO_SUCH_RENAME = (1, 50, 87)                 # how a file system says it does not know that rename
LOCK_AT = 0x7FFFFFFF                         # high half of the offset of the locked byte: past any text, so it can be read
NAMES_ANOTHER = 0x20000000                   # bit of a reparse tag: it leads elsewhere (a symlink, a junction)
NO_PRIVILEGE = 1314                          # what Windows says to a user who may not make symlinks
NO_SYMLINKS = 'Windows lets this user make no symlinks (developer mode is off)'


class _Tag(ctypes.Structure):
    _fields_ = [('attributes', W.DWORD), ('tag', W.DWORD)]


class _Basic(ctypes.Structure):
    _fields_ = [('times', ctypes.c_int64 * 4), ('attributes', W.DWORD)]


class _Overlapped(ctypes.Structure):
    _fields_ = [('internal', ctypes.c_void_p * 2), ('low', W.DWORD), ('high', W.DWORD), ('event', W.HANDLE)]


k = ctypes.WinDLL('kernel32', use_last_error=True)
k.CreateFileW.restype = W.HANDLE
k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
k.CloseHandle.argtypes = [W.HANDLE]
k.GetFileType.argtypes = [W.HANDLE]
k.SetFileInformationByHandle.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
k.GetFileInformationByHandleEx.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
k.LockFileEx.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, W.DWORD, ctypes.c_void_p]
k.UnlockFileEx.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, ctypes.c_void_p]
nt = ctypes.WinDLL('ntdll')
nt.RtlGetLastNtStatus.restype = W.DWORD


_symlinks = []        # what no_symlinks found, once


def _no_symlinks():
    """'' when this user can make symlinks, else why not: one is tried in the temporary folder."""
    if not _symlinks:
        at = os.path.join(tempfile.gettempdir(), 'aos-link-%d-%d' % (os.getpid(), time.monotonic_ns()))
        why = ''
        try:
            os.symlink('x', at)
            os.remove(at)
        except OSError as e:
            why = NO_SYMLINKS if e.winerror == NO_PRIVILEGE else 'a link could not be tried: %s' % (e.strerror or e)
        _symlinks.append(why)
    return _symlinks[0]


def caps():
    """Links to folders are always here (junctions); fifo is not built yet."""
    return {plat.LINK_DIR: '', plat.LINK_FILE: _no_symlinks()}


def _error(path=None, path2=None):
    """The last error of Windows as the OSError python makes of it."""
    code = ctypes.get_last_error()
    return OSError(None, ctypes.FormatError(code).strip(), path, code, path2)


def _said(number, path):
    return OSError(number, os.strerror(number), path)


def _open(path, access, how, flags, rights=None):
    """rights: security attributes for a file made here."""
    name = os.fsdecode(path)
    if '\0' in name:
        raise ValueError('embedded null character')      # ctypes would open what is before it
    h = k.CreateFileW(name, access, SHARE_ALL, rights, how, 0x80 | flags, None)
    if h == W.HANDLE(-1).value:
        status = nt.RtlGetLastNtStatus()      # asked first: any other call changes it; another thread's turn may have, then once more is tried
        e = _error(path)
        e.going = e.winerror == IN_USE[0] and status not in REFUSED
        raise e
    return h


def _tag(h):
    """(attributes, reparse tag) of what is open at h."""
    t = _Tag()
    if not k.GetFileInformationByHandleEx(h, TAG_INFO, ctypes.byref(t), ctypes.sizeof(t)):
        raise _error()
    return t.attributes, t.tag


def _leads(st):
    """st, of os.lstat, is that of a symlink or a junction."""
    return bool(st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT and st.st_reparse_tag & NAMES_ANOTHER)


def _folder(path):
    """A folder, not a link to one."""
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        return False
    return bool(st.st_file_attributes & stat.FILE_ATTRIBUTE_DIRECTORY) and not _leads(st)


def _patient(do, held=lambda e: e.winerror in IN_USE):
    """do(), tried again for up to WAIT s while Windows says that somebody has the file open (held(the error))."""
    end, nap = time.monotonic() + WAIT, 0.005
    while True:
        try:
            return do()
        except PermissionError as e:
            if not held(e) or time.monotonic() >= end:
                raise
        time.sleep(nap)
        nap = min(nap * 2, 0.05)


def _rename(new, path):
    """The rename that takes the old name away at once. False where the file system has none."""
    name = os.path.abspath(os.fsdecode(path))
    units = len(name.encode('utf-16-le', 'surrogatepass')) // 2

    class Info(ctypes.Structure):
        _fields_ = [('flags', W.DWORD), ('root', W.HANDLE), ('size', W.DWORD), ('name', ctypes.c_wchar * (units + 1))]
    h = _open(new, DELETE | READ_ATTRIBUTES, OPEN_EXISTING, AS_FOLDER | NOT_THROUGH)
    try:
        attributes, tag = _tag(h)
        if attributes & stat.FILE_ATTRIBUTE_DIRECTORY and not tag & NAMES_ANOTHER and os.path.lexists(path) and not _folder(path):
            raise _said(errno.ENOTDIR, path)      # Windows would do it
        info = Info(RENAME, None, units * 2, name)
        if k.SetFileInformationByHandle(h, RENAME_INFO_EX, ctypes.byref(info), ctypes.sizeof(info)):
            return True
        if ctypes.get_last_error() in NO_SUCH_RENAME:
            return False
        raise _error(new, path)
    finally:
        k.CloseHandle(h)


def replace(new, path):
    def once():
        try:
            if not _rename(new, path):
                os.replace(new, path)
        except PermissionError:
            if _folder(path) and not _folder(new):
                raise _said(errno.EISDIR, path) from None
            raise
    _patient(once)


def remove(path):
    def once():
        try:
            os.remove(path)
        except PermissionError:
            st = os.lstat(path)
            if _folder(path):
                raise _said(errno.EISDIR, path) from None
            if not st.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY or _leads(st):
                raise
            os.chmod(path, stat.S_IWRITE)      # a read-only file can be removed elsewhere, so here too
            try:
                os.remove(path)
            except OSError:
                os.chmod(path, stat.S_IREAD)
                raise
    _patient(once)


class Lock:
    """A held lock; release(), also by "with". A Lock that is only dropped changes nothing."""

    def __init__(self, fd, own):
        self._fd, self._own = fd, own      # own: lock() opened it, so release() closes it

    def release(self):
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if not k.UnlockFileEx(msvcrt.get_osfhandle(fd), 0, 1, 0, ctypes.byref(_Overlapped(high=LOCK_AT))):
                raise _error()
        finally:
            if self._own:
                os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.release()


def _opened(path, access, how, follow, private, flags):
    """A descriptor (flags: os.O_...) of what is at path, when made here and private for this user alone, that no program
    started here gets. ELOOP for a link when follow is false, EISDIR for a folder; else the error of Windows."""
    rights = _acl().for_new() if private else None
    try:
        h = _open(path, access, how, 0 if follow else NOT_THROUGH, rights)
    except PermissionError:
        try:
            st = os.lstat(path)
        except OSError:
            st = None
        if st and not follow and _leads(st):
            raise _said(errno.ELOOP, path) from None
        if os.path.isdir(path):
            raise _said(errno.EISDIR, path) from None
        raise
    try:
        if not follow and k.GetFileType(h) == ON_DISK and _tag(h)[1]:
            if _tag(h)[1] & NAMES_ANOTHER:
                raise _said(errno.ELOOP, path)
            k.CloseHandle(h)      # no link, but a file its file system must see to (one kept online, say)
            h = None
            h = _open(path, access, how, 0, rights)
        h, mine = None, h
        return _descriptor(mine, flags)
    finally:
        if h is not None:
            k.CloseHandle(h)


def _descriptor(h, flags):
    """The handle h as a descriptor; closed when it cannot be."""
    try:
        return msvcrt.open_osfhandle(h, flags | os.O_BINARY | os.O_NOINHERIT)
    except BaseException:
        k.CloseHandle(h)
        raise


def _try(fd, shared):
    """The lock is had now; False when another has it."""
    if k.LockFileEx(msvcrt.get_osfhandle(fd), 0x1 | (0 if shared else 0x2), 0, 1, 0, ctypes.byref(_Overlapped(high=LOCK_AT))):
        return True      # 0x1: do not wait; 0x2: for one alone
    if ctypes.get_last_error() != LOCKED:
        raise _error()
    return False


def lock(target, shared, wait, mode, follow):
    """Of mode only this: a new file is this user's alone when it gives others nothing; else it has the rights its folder gives."""
    own = isinstance(target, (str, bytes, os.PathLike))
    fd = _opened(target, RIGHTS_RW, OPEN_ALWAYS, follow, not mode & 0o077, os.O_RDWR) if own else target if isinstance(target, int) else target.fileno()
    held, nap = False, 0.001
    try:
        held = _try(fd, shared)
        while wait and not held:      # asked again and again: a wait inside Windows would not hear Ctrl-C
            time.sleep(nap)
            nap = min(nap * 2, 0.025)
            held = _try(fd, shared)
    finally:
        if own and not held:
            os.close(fd)
    return Lock(fd, own) if held else None


def make_link(target, path):
    """A symlink where this user may make one; else, to a folder, a junction, which keeps the whole path, not the text given."""
    to, at = os.fsdecode(target), os.fsdecode(path)
    whole = os.path.join(os.path.dirname(os.path.abspath(at)), to)
    folder = os.path.isdir(whole)
    try:
        os.symlink(to, at, target_is_directory=folder)
        return
    except OSError as e:
        if e.winerror != NO_PRIVILEGE:
            raise
    if os.path.lexists(at):
        raise _said(errno.EEXIST, path)
    if not folder:
        raise plat.NotHere(plat.LINK_FILE, NO_SYMLINKS)
    import _winapi
    _winapi.CreateJunction(os.path.normpath(whole), at)


def read_link(path):
    if not _leads(os.lstat(path)):
        return None
    to = os.readlink(os.fsdecode(path))
    to = plat.part('win', 'rel').plain(to)
    return os.fsencode(to) if isinstance(path, bytes) else to


def is_link(path):
    try:
        return _leads(os.lstat(path))
    except (OSError, ValueError):
        return False


def _acl():
    return plat.part('win', 'acl')


class _Looked:
    """target opened anew to look at or change its rights, whatever it was opened for before; closed by "with"."""

    def __init__(self, target, access, follow):
        if isinstance(target, int) or hasattr(target, 'fileno'):
            fd = target if isinstance(target, int) else target.fileno()
            self.h = plat.part('win', 'rel').opened(msvcrt.get_osfhandle(fd), '', access)
        else:
            self.h = _open(target, access, OPEN_EXISTING, AS_FOLDER | (0 if follow else NOT_THROUGH))

    def __enter__(self):
        return self.h

    def __exit__(self, *_):
        k.CloseHandle(self.h)


def make_private(target):
    """Its access list becomes this user alone; a read-only file can be written again."""
    acl = _acl()
    with _Looked(target, READ_LIST | WRITE_LIST | READ_ATTRIBUTES | WRITE_ATTRIBUTES, False) as h:
        attributes, tag = _tag(h)
        if tag & NAMES_ANOTHER:
            raise _said(errno.ELOOP, target)
        if not acl.mine(acl.look(h)[0]):      # its owner could give rights again
            raise _said(errno.EPERM, target if isinstance(target, (str, bytes, os.PathLike)) else None)
        folder = bool(attributes & stat.FILE_ATTRIBUTE_DIRECTORY)
        if not acl.alone(h):
            acl.only_me(h, folder)
            if acl.others(acl.look(h)[2], True):      # in a box Windows says yes and changes nothing
                raise _said(errno.EPERM, target if isinstance(target, (str, bytes, os.PathLike)) else None)
        if attributes & stat.FILE_ATTRIBUTE_READONLY and not folder:
            info = _Basic(attributes=attributes & ~stat.FILE_ATTRIBUTE_READONLY or stat.FILE_ATTRIBUTE_NORMAL)      # times 0: as they are
            if not k.SetFileInformationByHandle(h, BASIC_INFO, ctypes.byref(info), ctypes.sizeof(info)):
                raise _error()


def private_why(target, strict, owner, follow):
    acl = _acl()
    with _Looked(target, READ_LIST, follow) as h:
        whose, _, entries = acl.look(h)
    if owner and not acl.mine(whose):
        return 'owner ' + acl.NAMES.get(whose, whose)
    who = acl.others(entries, strict)
    return 'rights for ' + who if who else ''


def mine(target):
    with _Looked(target, READ_LIST, False) as h:
        return _acl().mine(_acl().look(h)[0])


def user_tag():
    return _acl().me()[0]


_OPEN = {      # how -> (the rights asked for, made or not, the flags of the descriptor, the mode of the file object)
    'r': (READ, OPEN_EXISTING, os.O_RDONLY, 'rb'),
    'rw': (RIGHTS_RW, OPEN_ALWAYS, os.O_RDWR, 'rb+'),
    'w': (WRITE, OPEN_ALWAYS, os.O_WRONLY, 'wb'),
    'a': (READ | APPEND, OPEN_ALWAYS, os.O_RDWR, 'ab+'),
    'add': (READ | APPEND, OPEN_EXISTING, os.O_WRONLY, 'ab'),      # READ: without it Windows locks no such file
    'new': (WRITE, CREATE_NEW, os.O_WRONLY, 'wb'),
    'touch': (WRITE, OPEN_ALWAYS, os.O_WRONLY, 'wb'),
}


def open_plain(path, how, follow, private, mode):
    """In shared mode. Tried again only while it is being removed or is held alone by another; a real refusal comes at once."""
    return _plain(path, how, private or not mode & 0o077,
                  lambda access, make, private, flags: _opened(path, access, make, follow and how != 'new', private, flags))


def _plain(path, how, private, opened):
    """open_plain for any way to come to a descriptor: opened(rights, made or not, private, flags)."""
    if how not in _OPEN:
        raise ValueError('no way to open is named %r' % (how,))
    access, make, flags, kind = _OPEN[how]

    def once():
        try:
            return opened(access, make, private, flags)
        except OSError as e:
            if how == 'new' and e.errno in (errno.EISDIR, errno.ELOOP):
                raise _said(errno.EEXIST, path) from None
            raise
    fd = _patient(once, lambda e: e.winerror == HELD or getattr(e, 'going', False))
    try:
        if k.GetFileType(msvcrt.get_osfhandle(fd)) != ON_DISK:
            raise OSError(errno.EINVAL, 'not a plain file', path)
        if how == 'w':
            os.ftruncate(fd, 0)
        return os.fdopen(fd, kind, buffering=0)
    except BaseException:
        os.close(fd)
        raise


def read_at(target, size, at):
    """By an open of its own: a read at an offset would move the place of the one given."""
    h = plat.part('win', 'rel').opened(msvcrt.get_osfhandle(target if isinstance(target, int) else target.fileno()), '', READ)
    with os.fdopen(_descriptor(h, os.O_RDONLY), 'rb', buffering=0) as f:
        f.seek(at)
        out = b''
        while len(out) < size:
            b = f.read(size - len(out))
            if not b:
                break
            out += b
        return out


def _copy_basic(src, dst, times):
    """dst (handles both) becomes read-only or not as src is; with times also its times of reading and writing."""
    was, info = _Basic(), _Basic()
    for h, into in ((src, was), (dst, info)):
        if not k.GetFileInformationByHandleEx(h, BASIC_INFO, ctypes.byref(into), ctypes.sizeof(into)):
            raise _error()
    only = stat.FILE_ATTRIBUTE_READONLY
    if not info.attributes & stat.FILE_ATTRIBUTE_DIRECTORY:
        info.attributes = info.attributes & ~only | was.attributes & only or stat.FILE_ATTRIBUTE_NORMAL
    info.times[:] = [0, was.times[1], was.times[2], 0] if times else [0] * 4      # 0: as it is
    if k.SetFileInformationByHandle(dst, BASIC_INFO, ctypes.byref(info), ctypes.sizeof(info)):
        return
    if ctypes.get_last_error() != IN_USE[0]:
        raise _error()
    again = plat.part('win', 'rel').opened(dst, '', WRITE_ATTRIBUTES)      # dst was opened without that right
    try:
        if not k.SetFileInformationByHandle(again, BASIC_INFO, ctypes.byref(info), ctypes.sizeof(info)):
            raise _error()
    finally:
        k.CloseHandle(again)
