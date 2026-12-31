# rel.py: opens on Windows that start at an open file or folder, not at a path, and what is set or read on such a handle; a part of b_file and b_hold.
import ctypes
import errno
import os
import struct
from ctypes import wintypes as W

LIST, LOOK, SET, SYNC, DELETE = 0x1, 0x80, 0x100, 0x100000, 0x10000      # rights: list a folder, look at it, set its times and attributes, wait, remove or rename
OPEN, CREATE, OPEN_IF = 1, 2, 3                       # it must be there | must not | either
ITSELF, FOLDER, NO_FOLDER = 0x200000, 0x1, 0x40       # a link is opened, not followed; only a folder; no folder
WAITS = 0x20                                          # reads and writes come back when they are done
SHARE_ALL, ANY_CASE = 7, 0x40
GOING, A_FOLDER, IN_USE = 0xC0000056, 0xC00000BA, 0xC0000121      # it is being removed; it is a folder; its program runs
NO_HANDLE = 0xC0000008                                # what a box is told when a rename names its new folder by a handle
MEANS = {0xC0000103: errno.ENOTDIR, 0xC0000278: errno.ELOOP, 0xC0000280: errno.ELOOP}      # python has no fit name for these; ELOOP: the held folder itself was made a link
STANDARD, DISPOSITION, FULL_DIR, FULL_DIR_FIRST = 1, 4, 14, 15      # classes of file information (kernel32)
DISPOSITION_EX, RENAME, RENAME_EX = 64, 10, 65        # the same (ntdll)
UNKNOWN = (0xC0000003, 0xC000000D, 0xC0000010, 0xC00000BB)      # how a file system says that it does not know a class
GET_LINK, SET_LINK = 0x900A8, 0x900A4                 # FSCTL_GET_REPARSE_POINT, FSCTL_SET_REPARSE_POINT
JUNCTION, SYMLINK, WSL_LINK = 0xA0000003, 0xA000000C, 0xA000001D

P = ctypes.c_void_p
k = ctypes.WinDLL('kernel32', use_last_error=True)
nt = ctypes.WinDLL('ntdll')
k.CloseHandle.argtypes = [W.HANDLE]
k.GetFileInformationByHandleEx.argtypes = k.SetFileInformationByHandle.argtypes = [W.HANDLE, ctypes.c_int, P, W.DWORD]
k.GetFinalPathNameByHandleW.argtypes = [W.HANDLE, P, W.DWORD, W.DWORD]
k.DeviceIoControl.argtypes = [W.HANDLE, W.DWORD, P, W.DWORD, P, W.DWORD, P, P]
nt.NtCreateFile.argtypes = [P, W.DWORD, P, P, P, W.DWORD, W.DWORD, W.DWORD, W.DWORD, P, W.DWORD]
nt.NtSetInformationFile.argtypes = [W.HANDLE, P, P, W.DWORD, ctypes.c_int]
nt.NtCreateFile.restype = nt.NtSetInformationFile.restype = W.DWORD
nt.RtlNtStatusToDosError.argtypes = [W.DWORD]


class _Text(ctypes.Structure):
    _fields_ = [('size', W.WORD), ('room', W.WORD), ('at', P)]


class _Object(ctypes.Structure):
    _fields_ = [('length', W.ULONG), ('root', W.HANDLE), ('name', P), ('flags', W.ULONG), ('security', P), ('quality', P)]


class _Standard(ctypes.Structure):
    _fields_ = [('sizes', ctypes.c_int64 * 2), ('links', W.DWORD), ('going', ctypes.c_byte), ('folder', ctypes.c_byte)]


def said(number, name=None):
    return OSError(number, os.strerror(number), name)


def last(name=None):
    code = ctypes.get_last_error()
    return OSError(None, ctypes.FormatError(code).strip(), name, code)


def _failed(status, name, root):
    """The OSError of a status. .status; .going: it is being removed; .soon: another program has it, or it is being removed: try again."""
    if status == GOING and going(root):
        e = said(errno.ENOENT, name)      # the folder itself is gone: nothing will ever be made in it
    elif status in MEANS:
        e = said(MEANS[status], name)
    else:
        code = nt.RtlNtStatusToDosError(status)
        e = OSError(None, ctypes.FormatError(code).strip(), name, code)
    e.status, e.going = status, status == GOING and e.errno != errno.ENOENT
    e.soon = e.going or getattr(e, 'winerror', 0) == 32
    return e


def going(h):
    s = _Standard()
    return bool(k.GetFileInformationByHandleEx(h, STANDARD, ctypes.byref(s), ctypes.sizeof(s)) and s.going)


def opened(root, name, access, how=OPEN, options=ITSELF, security=None):
    """A handle of name in the folder open at root, wherever that folder is by now; name '': what is open at root, once more.
    name is one name: the caller has asked is_name. security: a security descriptor for what is made here."""
    raw = name.encode('utf-16-le', 'surrogatepass')
    if len(raw) > 0xFFF0:
        raise said(errno.ENAMETOOLONG, name)
    text = ctypes.create_string_buffer(raw + b'\0\0')
    u = _Text(len(raw), len(raw) + 2, ctypes.addressof(text))
    o = _Object(ctypes.sizeof(_Object), root, ctypes.addressof(u), ANY_CASE, security, None)
    h, answer = W.HANDLE(), (P * 2)()
    status = nt.NtCreateFile(ctypes.byref(h), access | SYNC | LOOK, ctypes.byref(o), answer, None, 0x80, SHARE_ALL, how, options | WAITS, None, 0)
    if status:
        raise _failed(status, name or None, root)
    return h.value


def _set(h, kind, data, name):
    answer = (P * 2)()
    return nt.NtSetInformationFile(h, answer, data, len(data), kind), name


def drop(h, name):
    """Takes what is open at h away, its name at once where the file system can, also when it is read-only or open elsewhere."""
    status, _ = _set(h, DISPOSITION_EX, struct.pack('<L', 0x1 | 0x2 | 0x10), name)
    if status in UNKNOWN:
        if k.SetFileInformationByHandle(h, DISPOSITION, b'\1', 1):
            return
        raise last(name)
    if status:
        e = _failed(status, name, h)
        e.soon = e.soon or status == IN_USE
        raise e


def move(h, root, name):
    """What is open at h gets this name in the folder open at root, None: in the folder it is in; one that is there is replaced.
    A box may not name another folder by a handle: then it goes by the path that folder has now."""
    status = _move(h, root, name)
    if status == NO_HANDLE and root:
        status = _move(h, None, '\\??\\' + _long(where(root).rstrip('\\')) + '\\' + name)
    if status:
        e = _failed(status, name, root or h)
        e.soon = e.soon or getattr(e, 'winerror', 0) == 5 and status != A_FOLDER      # so Windows says that somebody has the old one open
        raise e


def _move(h, root, name):
    raw = name.encode('utf-16-le', 'surrogatepass')
    for kind, how in ((RENAME_EX, 0x1 | 0x2 | 0x40), (RENAME, 1)):      # over an old one, its name goes at once, read-only or not
        status, _ = _set(h, kind, struct.pack('<LxxxxQL', how, root or 0, len(raw)) + raw + b'\0\0\0\0', name)
        if status not in UNKNOWN:
            break
    return status


def names(h, limit):
    """The names in the folder open at h (with the right LIST), in the system's order, from the first; at most limit."""
    out, buf, kind = [], ctypes.create_string_buffer(65536), FULL_DIR_FIRST
    while k.GetFileInformationByHandleEx(h, kind, buf, len(buf)):
        kind, at, raw = FULL_DIR, 0, buf.raw
        while True:
            more, size = struct.unpack_from('<L', raw, at)[0], struct.unpack_from('<L', raw, at + 60)[0]
            name = raw[at + 68:at + 68 + size].decode('utf-16-le', 'surrogatepass')
            if name not in ('.', '..'):
                if limit is not None and len(out) >= limit:
                    return out
                out.append(name)
            if not more:
                break
            at += more
    if ctypes.get_last_error() not in (2, 18):      # none, no more
        raise last()
    return out


def plain(text):
    """A whole path as people write it: Windows gives it in one of its long forms."""
    if text[:4] in ('\\\\?\\', '\\??\\'):
        if text[4:8].upper() == 'UNC\\':
            return '\\\\' + text[8:]
        if text[5:6] == ':':
            return text[4:]
    return text


def _long(path):
    return 'UNC\\' + path[2:] if path.startswith('\\\\') else path


def where(h):
    """The path of what is open at h, as it is now."""
    size = 1024
    while True:
        buf = ctypes.create_unicode_buffer(size)
        got = k.GetFinalPathNameByHandleW(h, buf, size, 0)
        if not got:
            raise last()
        if got < size:
            return plain(buf.value)
        size = got + 1


def link_text(h):
    """Where the link open at h leads."""
    buf, got = ctypes.create_string_buffer(16384), W.DWORD()
    if not k.DeviceIoControl(h, GET_LINK, None, 0, buf, len(buf), ctypes.byref(got), None):
        raise last()
    raw = buf.raw[:got.value]
    tag, = struct.unpack_from('<L', raw)
    if tag == WSL_LINK:
        return raw[12:].decode('utf-8', 'surrogateescape')
    if tag not in (JUNCTION, SYMLINK):
        raise OSError(errno.EINVAL, 'a link of an unknown kind (%#x)' % tag)
    at, size = struct.unpack_from('<HH', raw, 8)
    at += 20 if tag == SYMLINK else 16
    return plain(raw[at:at + size].decode('utf-16-le', 'surrogatepass'))


def make_junction(h, whole):
    """The empty folder open at h (with the right SET) becomes a junction to the folder whole."""
    real, shown = (x.encode('utf-16-le', 'surrogatepass') for x in ('\\??\\' + whole, whole))
    data = struct.pack('<HHHH', 0, len(real), len(real) + 2, len(shown)) + real + b'\0\0' + shown + b'\0\0'
    data, got = struct.pack('<LHH', JUNCTION, len(data), 0) + data, W.DWORD()
    if not k.DeviceIoControl(h, SET_LINK, data, len(data), None, 0, ctypes.byref(got), None):
        raise last()
