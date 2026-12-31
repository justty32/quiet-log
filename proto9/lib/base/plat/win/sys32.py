# sys32.py: the calls of Windows that starting, ending and seeing processes need, and what is read with them; a part of b_proc and b_view.
import ctypes
import struct
from ctypes import wintypes as W

P = ctypes.c_void_p
k = ctypes.WinDLL('kernel32', use_last_error=True)
nt = ctypes.WinDLL('ntdll')
for _name, _back, _args in (
        ('OpenProcess', W.HANDLE, [W.DWORD, W.BOOL, W.DWORD]), ('CloseHandle', W.BOOL, [W.HANDLE]),
        ('GetProcessTimes', W.BOOL, [W.HANDLE, P, P, P, P]), ('GetProcessId', W.DWORD, [W.HANDLE]), ('LocalFree', P, [P]),
        ('CreateFileW', W.HANDLE, [W.LPCWSTR, W.DWORD, W.DWORD, P, W.DWORD, W.DWORD, W.HANDLE]),
        ('GetFinalPathNameByHandleW', W.DWORD, [W.HANDLE, W.LPWSTR, W.DWORD, W.DWORD]), ('WaitForSingleObject', W.DWORD, [W.HANDLE, W.DWORD]),
        ('TerminateProcess', W.BOOL, [W.HANDLE, W.UINT]), ('ReadProcessMemory', W.BOOL, [W.HANDLE, P, P, ctypes.c_size_t, P]),
        ('CreateToolhelp32Snapshot', W.HANDLE, [W.DWORD, W.DWORD]), ('Process32FirstW', W.BOOL, [W.HANDLE, P]), ('Process32NextW', W.BOOL, [W.HANDLE, P]),
        ('CreateEventW', W.HANDLE, [P, W.BOOL, W.BOOL, W.LPCWSTR]), ('OpenEventW', W.HANDLE, [W.DWORD, W.BOOL, W.LPCWSTR]), ('SetEvent', W.BOOL, [W.HANDLE]), ('ResetEvent', W.BOOL, [W.HANDLE]),
        ('CreateFileMappingW', W.HANDLE, [W.HANDLE, P, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR]), ('OpenFileMappingW', W.HANDLE, [W.DWORD, W.BOOL, W.LPCWSTR]),
        ('MapViewOfFile', P, [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, ctypes.c_size_t]), ('UnmapViewOfFile', W.BOOL, [P]),
        ('CreateJobObjectW', W.HANDLE, [P, W.LPCWSTR]), ('OpenJobObjectW', W.HANDLE, [W.DWORD, W.BOOL, W.LPCWSTR]),
        ('AssignProcessToJobObject', W.BOOL, [W.HANDLE, W.HANDLE]), ('TerminateJobObject', W.BOOL, [W.HANDLE, W.UINT]),
        ('QueryInformationJobObject', W.BOOL, [W.HANDLE, ctypes.c_int, P, W.DWORD, P])):
    _f = getattr(k, _name)
    _f.restype, _f.argtypes = _back, _args
nt.NtQueryInformationProcess.argtypes = [W.HANDLE, ctypes.c_int, P, W.ULONG, P]
nt.NtQuerySystemInformation.argtypes = [ctypes.c_int, P, W.ULONG, P]
nt.NtQueryInformationFile.argtypes = nt.NtSetInformationFile.argtypes = [W.HANDLE, P, P, W.ULONG, ctypes.c_int]
nt.NtResumeProcess.argtypes = nt.NtSuspendProcess.argtypes = [W.HANDLE]

SYNC, END, READ, LOOK, HALT = 0x100000, 0x1, 0x10, 0x1000, 0x800      # rights to a process: wait for it, end it, read its memory, look, halt it
HANDLE_SELF = W.HANDLE(-1)                               # this process, wherever a handle of one is wanted
WAITS = 258                                              # what a wait says when the time is up
FOREVER = 0xFFFFFFFF


class Entry(ctypes.Structure):
    _fields_ = [('size', W.DWORD), ('usage', W.DWORD), ('pid', W.DWORD), ('heap', ctypes.c_size_t), ('module', W.DWORD), ('threads', W.DWORD),
                ('parent', W.DWORD), ('priority', W.LONG), ('flags', W.DWORD), ('name', ctypes.c_wchar * 260)]


def error():
    return ctypes.WinError(ctypes.get_last_error())


def need(ok):
    if not ok:
        raise error()
    return ok


class Opened:
    """with Opened(pid, rights) as h: a handle of that process, or None when there is none (none is True then) or it may not be opened."""

    def __init__(self, pid, rights):
        there = 0 < pid < 1 << 32
        self.h = k.OpenProcess(rights, False, pid) if there else None
        self.none = not self.h and (not there or ctypes.get_last_error() == 87)      # one that is there and not ours, or hidden by the box, is 5
        if self.h and k.GetProcessId(self.h) not in (0, pid):      # Windows opens 4 for 5, 6 and 7 too (0: rights without LOOK)
            self.__exit__()
            self.h, self.none = None, True

    def __enter__(self):
        return self.h

    def __exit__(self, *_):
        if self.h:
            k.CloseHandle(self.h)


def ended(h):
    """What is open at h has ended (h with the right SYNC). A pid is still taken while anybody holds a handle, so asking for the pid is not enough."""
    return k.WaitForSingleObject(h, 0) == 0      # a wait that failed is no end


def started(h):
    """When it started, in milliseconds since 1601: exact also in the numbers of JavaScript and Lua."""
    t = (ctypes.c_uint64 * 4)()
    need(k.GetProcessTimes(h, *(ctypes.byref(t, 8 * i) for i in range(4))))
    return t[0] // 10000


def ident(pid):
    with Opened(pid, SYNC | LOOK) as h:
        return None if not h or ended(h) else (pid, started(h))


def everyone():
    """{pid: (pid of the parent, name)} of all processes. The parent may have ended and its pid be another's by now."""
    snap, out, e = k.CreateToolhelp32Snapshot(2, 0), {}, Entry(size=ctypes.sizeof(Entry))
    if snap == W.HANDLE(-1).value:
        raise error()
    try:
        there = k.Process32FirstW(snap, ctypes.byref(e))
        while there:
            out[e.pid] = (e.parent, e.name)
            there = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return out


def below(pid):
    """The idents of all that are found below pid, itself first; a child is one that is younger than its parent."""
    first, table, out = ident(pid), everyone(), []
    if first:
        out.append(first)
    for p, at in out:
        for c, (parent, _) in table.items():
            if parent == p and c not in (0, p) and all(c != x[0] for x in out):
                i = ident(c)
                if i and i[1] >= at:
                    out.append(i)
    return out


def _params(pid, read):
    """read(get, at) of a process of this user; at: where its start parameters are, get(at, size): bytes of its memory. OSError when they cannot be read."""
    with Opened(pid, LOOK | READ) as h:
        if not h:
            raise error()
        info = (P * 6)()      # the second: where its environment block (PEB) is
        code = nt.NtQueryInformationProcess(h, 0, info, ctypes.sizeof(info), None)
        if code or not info[1]:
            raise OSError('cannot look at process %d: %#x' % (pid, code & 0xFFFFFFFF))

        def get(at, size):
            b = ctypes.create_string_buffer(size)
            need(k.ReadProcessMemory(h, at, b, size, None))
            return b.raw
        return read(get, struct.unpack('Q', get(info[1] + 0x20, 8))[0])


def command_line(pid):
    """The one line a process was started with; OSError when it cannot be read."""
    def read(get, params):
        size, at = struct.unpack('H6xQ', get(params + 0x70, 16))
        return get(at, size).decode('utf-16-le', 'surrogatepass') if size else ''
    return _params(pid, read)


def environ(pid):
    """{NAME: value} of a process of this user as it is now, names in capitals. OSError when it cannot be read (also one outside, from a box)."""
    def read(get, params):
        at, = struct.unpack('Q', get(params + 0x80, 8))
        size, = struct.unpack('Q', get(params + 0x3F0, 8))
        return get(at, size).decode('utf-16-le', 'surrogatepass').split('\0\0')[0]
    return {n.upper(): v for n, eq, v in (x.partition('=') for x in _params(pid, read).split('\0')) if eq and n}
