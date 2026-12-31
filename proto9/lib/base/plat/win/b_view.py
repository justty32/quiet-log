# b_view.py: the family "view" on Windows: processes, their state, use, arguments and environment, from one table of all processes and a look at each.
import ctypes
import functools
import os
import struct
import time
from ctypes import wintypes as W

import plat

_P = ctypes.c_void_p
FRESH = 0.1                  # s the table of all processes is used again: kernuse asks for the children of each process in turn
SHORT = 0xC0000004           # what the system says when the buffer is too small
RENAME, USERS_OF_FILE = 10, 47                # FileRenameInformation, FileProcessIdsUsingFileInformation
DELETE, OF_A_FOLDER = 0x10000, 0x02200000      # the right to rename; a folder may be opened, a link itself
BOOT_ID = 0x7FFE02C4         # where every process can read the number of the start of the system (KUSER_SHARED_DATA.BootId)
_kept = (0.0, None)          # when the table was read, the table


@functools.lru_cache(None)
def _sys():
    return plat.part('win', 'sys32')


def caps():
    """The environment of a process of the same user can be read; it is the one of now, but for the AOS_ names of what platproc started."""
    return {plat.PROC_ENV: ''}


class _Entry:
    __slots__ = ('parent', 'at', 'cpu', 'memory', 'name')      # at: start in 100 ns since 1601; cpu: whole microseconds


def _read():
    size = 1 << 20
    while True:
        b = ctypes.create_string_buffer(size)
        code = _sys().nt.NtQuerySystemInformation(5, b, size, None) & 0xFFFFFFFF
        if code != SHORT:
            break
        size *= 2
    if code:
        raise OSError('the processes cannot be listed: %#x' % code)
    out, at = {}, 0
    while True:
        more, = struct.unpack_from('I', b, at)
        e = _Entry()
        e.memory, = struct.unpack_from('Q', b, at + 8)      # what is resident and not shared
        e.at, user, kernel = struct.unpack_from('qqq', b, at + 32)
        size, _, text, pid, e.parent = struct.unpack_from('HH4xQ8xQQ', b, at + 56)
        e.cpu, e.name = (user + kernel) // 10, ctypes.string_at(text, size) if text else b''
        if pid:      # 0 is no process: the time nothing ran
            out[pid] = e
        if not more:
            break
        at += more
    for e in out.values():      # a pid is given out again soon: one that is younger than its child is not the parent, that one has ended
        up = out.get(e.parent)
        if not up or up.at > e.at:
            e.parent = 0
    return out


def _table(fresh=False):
    global _kept
    when, table = _kept
    if fresh or table is None or not 0 <= time.monotonic() - when < FRESH:
        table = _read()
        _kept = (time.monotonic(), table)
    return table


def _gone(pid):
    return ProcessLookupError(3, 'there is no process %s' % pid)


def _entry(pid):
    """The entry of a process that is there now: one that ended, or whose pid is another's by now, is not taken from a table read before."""
    e = _table().get(pid)
    opened = _sys().Opened(pid, _sys().SYNC | _sys().LOOK)
    with opened as h:
        if opened.none or h and _sys().ended(h):
            raise _gone(pid)
        if not e or h and _sys().started(h) != e.at // 10000:
            e = _table(True).get(pid)
    if not e:      # ended just now, or hidden by the box
        raise _gone(pid)
    return e


def pids(mine=False):
    found = list(_table(True))
    if not mine:
        return found
    me = _owner(os.getpid())
    if me is None:
        raise OSError('this process cannot tell its own account')
    return [pid for pid in found if _owner(pid) == me]


@functools.lru_cache(None)
def _advapi():
    a = ctypes.WinDLL('advapi32', use_last_error=True)
    a.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, _P]
    a.GetTokenInformation.argtypes = [W.HANDLE, ctypes.c_int, _P, W.DWORD, _P]
    return a


def _owner(pid):
    """The account of a process as bytes (its SID), or None when it cannot be told."""
    a, token = _advapi(), W.HANDLE()
    with _sys().Opened(pid, _sys().LOOK) as h:
        if not h or not a.OpenProcessToken(h, 8, ctypes.byref(token)):
            return None
    try:
        b, n = ctypes.create_string_buffer(256), W.DWORD()
        if not a.GetTokenInformation(token, 1, b, len(b), ctypes.byref(n)):
            return None
        sid, = struct.unpack_from('Q', b)
        return ctypes.string_at(sid, 8 + 4 * ctypes.string_at(sid, 2)[1])
    finally:
        _sys().k.CloseHandle(token)


def row(pid):
    """No parent gets the CPU of its ended children here, so cpu_ended is 0. A parent that has ended is none: 0, as at the top."""
    pid = int(pid)
    e = _entry(pid)
    cpu = e.cpu
    with _sys().Opened(pid, _sys().LOOK) as h:      # the table may be 0.1 s old
        t = (ctypes.c_uint64 * 4)()
        if h and _sys().k.GetProcessTimes(h, *(ctypes.byref(t, 8 * i) for i in range(4))) and t[0] == e.at:
            cpu = (t[2] + t[3]) // 10
    age = time.time() + 11644473600 - e.at / 1e7      # from 1601 to 1970
    return e.parent, str(e.at // 10000), False, max(0.0, age), cpu, 0


def memory(pid):
    return _entry(int(pid)).memory


def children(pid):
    pid = int(pid)
    _entry(pid)
    return [c for c, e in _table().items() if e.parent == pid]


def can_measure():
    return True


def tree(pids):
    try:
        table = _table(True)
    except OSError:
        return []
    below = {}
    for c, e in table.items():
        below.setdefault(e.parent, []).append(c)
    tops = [int(p) for p in pids if int(p) in table]
    seen, out, todo = set(tops), [], list(tops)
    while todo:
        for c in below.get(todo.pop(), ()):
            if c not in seen:
                seen.add(c)
                todo.append(c)
                out.append((c, str(table[c].at // 10000)))
    return out


def parent(pid):
    try:
        return _entry(int(pid)).parent
    except (OSError, ValueError):
        return None


def name_of(pid):
    """The name of its program file, whole."""
    return _entry(int(pid)).name.decode('utf-16-le', 'surrogatepass').encode('utf-8', 'surrogatepass')


def argv_text(pid, most=None):
    """Windows keeps one line; it is cut into words by the system's own rule."""
    line = _sys().command_line(int(pid))
    if not line.strip():
        return b''
    shell, n = ctypes.WinDLL('shell32', use_last_error=True), ctypes.c_int()
    shell.CommandLineToArgvW.restype, shell.CommandLineToArgvW.argtypes = _P, [W.LPCWSTR, _P]
    at = _sys().need(shell.CommandLineToArgvW(line, ctypes.byref(n)))
    try:
        words = (ctypes.c_wchar_p * n.value).from_address(at)[:]
    finally:
        _sys().k.LocalFree(at)
    return ''.join(w + '\0' for w in words).encode('utf-8', 'surrogatepass')[:most]


def env_text(pid, most=None):
    """Names in capitals. As it is now; only the AOS_ names of what platproc started are those of its start (started.py)."""
    return ''.join('%s=%s\0' % x for x in plat.part('win', 'started').env_of(int(pid)).items()).encode('utf-8', 'surrogatepass')[:most]


def there(pid):
    opened = _sys().Opened(int(pid), _sys().SYNC | _sys().LOOK)
    with opened as h:
        return not (opened.none or h and _sys().ended(h))      # one that may not be opened is there


def folder_in_use(path):
    """The system gives a folder no new name while anything in it is open or somebody stands in it. So it is asked to give the folder
    the name it has: that moves nothing, and is refused then. Whose process it is, is not told: one of another account counts too."""
    s = _sys()
    h = s.k.CreateFileW(path, DELETE, 7, None, 3, OF_A_FOLDER, None)
    if h == W.HANDLE(-1).value:
        return ctypes.get_last_error() not in (2, 3)      # not there; else somebody stands in it (32), or it cannot be told
    try:
        text, said = ctypes.create_unicode_buffer(1 << 15), (_P * 2)()
        s.need(0 < s.k.GetFinalPathNameByHandleW(h, text, len(text), 0) < len(text))
        name = text.value.replace('\\\\?\\', '\\??\\', 1).encode('utf-16-le', 'surrogatepass')      # as the disk spells it: another spelling would be a change
        new = struct.pack('I4xQI', 0, 0, len(name)) + name + b'\0\0'
        if s.nt.NtSetInformationFile(h, said, new, len(new), RENAME):
            return True
        users = ctypes.create_string_buffer(1 << 12)      # the folder itself, only opened (as a held one is), does not hinder that: who has it open
        return bool(s.nt.NtQueryInformationFile(h, said, users, len(users), USERS_OF_FILE) or struct.unpack_from('I', users)[0])
    except OSError:
        return True
    finally:
        s.k.CloseHandle(h)


def boot_id():
    """Another number at each start of the system. A start time counts from 1601 here, so it is not needed to tell two apart."""
    return str(W.ULONG.from_address(BOOT_ID).value)
