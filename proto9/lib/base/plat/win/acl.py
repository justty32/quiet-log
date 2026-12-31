# acl.py: whose a file on Windows is and who has rights on it, read and set on an open handle; a part of b_file.
import ctypes
from ctypes import wintypes as W

OWNER, DACL, PROTECTED = 0x1, 0x4, 0x80000000        # what of the security is meant; PROTECTED: nothing comes from the folder above
FILE_OBJECT = 1
FULL = 0x1F01FF                                      # every right on a file
# rights that change it: write, append, attributes (both), what is in a folder, delete, the list, the owner; GENERIC_ALL and _WRITE
CHANGES = 0x2 | 0x4 | 0x10 | 0x100 | 0x40 | 0x10000 | 0x40000 | 0x80000 | 0x10000000 | 0x40000000
ALLOWED = (0, 4, 5, 9, 11)                           # kinds of entry that give rights
WITH_TYPES = (5, 11)                                 # of these, those with object types before the account
INHERIT_ONLY = 0x8                                   # an entry for what is made below, not for this one
SYSTEM = ('S-1-5-18', 'S-1-5-32-544')                # as root elsewhere: nothing can be kept from these
OWNER_RIGHTS = 'S-1-3-4'
NAMES = {'S-1-1-0': 'Everyone', 'S-1-5-11': 'Authenticated Users', 'S-1-5-32-545': 'Users', 'S-1-15-2-1': 'all app packages'}

a = ctypes.WinDLL('advapi32', use_last_error=True)
k = ctypes.WinDLL('kernel32', use_last_error=True)
P = ctypes.c_void_p
a.GetSecurityInfo.argtypes = [W.HANDLE, ctypes.c_int, W.DWORD, P, P, P, P, P]
a.SetSecurityInfo.argtypes = [W.HANDLE, ctypes.c_int, W.DWORD, P, P, P, P]
a.ConvertSidToStringSidW.argtypes = [P, P]
a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [W.LPCWSTR, W.DWORD, P, P]
a.GetSecurityDescriptorDacl.argtypes = [P, P, P, P]
a.GetSecurityDescriptorControl.argtypes = [P, P, P]
a.GetAce.argtypes = [P, W.DWORD, P]
a.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, P]
a.GetTokenInformation.argtypes = [W.HANDLE, ctypes.c_int, P, W.DWORD, P]
k.LocalFree.argtypes = [P]
k.CloseHandle.argtypes = [W.HANDLE]
k.GetCurrentProcess.restype = W.HANDLE
_me = []


def _need(ok):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())


def _text(sid):
    s = W.LPWSTR()
    _need(a.ConvertSidToStringSidW(sid, ctypes.byref(s)))
    try:
        return s.value
    finally:
        k.LocalFree(s)


def me():
    """(the account of this process, the account its new files belong to): the same but for a raised administrator."""
    if not _me:
        t, size = W.HANDLE(), W.DWORD()
        _need(a.OpenProcessToken(k.GetCurrentProcess(), 0x8, ctypes.byref(t)))      # TOKEN_QUERY
        try:
            got = []
            for what in (1, 4):      # TokenUser, TokenOwner: each begins with a pointer to the account
                buf = ctypes.create_string_buffer(512)
                _need(a.GetTokenInformation(t, what, buf, len(buf), ctypes.byref(size)))
                got.append(_text(P.from_buffer(buf).value))
            _me[:] = got
        finally:
            k.CloseHandle(t)
    return tuple(_me)


def look(h):
    """(owner, whether the list stands alone, its entries [(account, rights)] that hold for h itself, or None: no list, so
    everybody may do everything)."""
    owner, dacl, sd = P(), P(), P()
    code = a.GetSecurityInfo(h, FILE_OBJECT, OWNER | DACL, ctypes.byref(owner), None, ctypes.byref(dacl), None, ctypes.byref(sd))
    if code:
        raise ctypes.WinError(code)
    try:
        control, rev = W.WORD(), W.DWORD()
        _need(a.GetSecurityDescriptorControl(sd, ctypes.byref(control), ctypes.byref(rev)))
        return _text(owner), bool(control.value & 0x1000), _entries(dacl.value) if dacl.value else None
    finally:
        k.LocalFree(sd)


def _entries(dacl):
    out = []
    for i in range(W.WORD.from_address(dacl + 4).value):
        at = P()
        _need(a.GetAce(dacl, i, ctypes.byref(at)))
        kind, flags = ctypes.string_at(at.value, 2)
        if kind not in ALLOWED or flags & INHERIT_ONLY:      # one that takes rights away is not counted: the answer is then too strict
            continue
        sid = at.value + 8
        if kind in WITH_TYPES:
            has = W.DWORD.from_address(sid).value
            sid += 4 + 16 * bool(has & 1) + 16 * bool(has & 2)
        out.append((_text(sid), W.DWORD.from_address(at.value + 4).value))
    return out


def mine(owner):
    return owner in me()


def alone(h):
    """The list of h stands alone and gives this account everything and nobody else anything."""
    _, own, entries = look(h)
    return own and bool(entries) and all(e == (me()[0], FULL) for e in entries)


def others(entries, strict):
    """The first account besides this one and the system that can change it (strict: that has any right), or ''."""
    if entries is None:
        return 'everybody (it has no list)'
    for who, rights in entries:
        if rights & (0xFFFFFFFF if strict else CHANGES) and who not in me() + SYSTEM + (OWNER_RIGHTS,):
            return NAMES.get(who, who)
    return ''


def _list(folder):
    """A security descriptor: this account, everything; for a folder also for what is and will be in it. The caller frees it."""
    sd = P()
    words = 'D:P(A;%s;FA;;;%s)' % ('OICI' if folder else '', me()[0])
    _need(a.ConvertStringSecurityDescriptorToSecurityDescriptorW(words, 1, ctypes.byref(sd), None))
    return sd


def only_me(h, folder):
    """The list of h becomes that of _list."""
    sd, dacl, there, by_default = _list(folder), P(), W.BOOL(), W.BOOL()
    try:
        _need(a.GetSecurityDescriptorDacl(sd, ctypes.byref(there), ctypes.byref(dacl), ctypes.byref(by_default)))
        code = a.SetSecurityInfo(h, FILE_OBJECT, DACL | PROTECTED, None, None, dacl, None)
        if code:
            raise ctypes.WinError(code)
    finally:
        k.LocalFree(sd)


class _Attributes(ctypes.Structure):
    _fields_ = [('size', W.DWORD), ('descriptor', P), ('inherit', W.BOOL)]


_new = {}


def descriptor(folder):
    """The security descriptor of a file or folder made for this account alone; made once, kept."""
    if folder not in _new:
        _new[folder] = _list(folder)
    return _new[folder]


def for_new():
    """The same for a file, as security attributes."""
    return ctypes.byref(_Attributes(ctypes.sizeof(_Attributes), descriptor(False), False))
