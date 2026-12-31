# platpath.py: what a path is on this system ("The file system and objects" in the details of aos-spec/base); pure functions, imports only plat.
import plat

WINDOWS_ABS = r'[A-Za-z]:[\\/]|\\\\'
WINDOWS_ROOT = r'[A-Za-z]:[\\/]|\\\\[^\\/]+[\\/][^\\/]+[\\/]?'      # a drive, or a share of a host
WINDOWS_ODD = r'[\x00-\x1f\\:<>"|?*]|[. ]$'
WINDOWS_DEVICE = r'(?i)(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9\u00b9\u00b2\u00b3]) *(?:\.|$)'
WINDOWS_HEAD = r'[\\/]{2}[?.][\\/](?:[A-Za-z]:)?[\\/]?|[\\/]{2}[^\\/]*[\\/]?[^\\/]*[\\/]?|(?:[A-Za-z]:)?[\\/]?'
SEPS = '/\\' if plat.rules() == plat.WINDOWS else '/'      # what separates names here, for strip and rstrip


def is_abs(p, rules=None):
    """True when p (text or bytes) is an absolute path. unix: it starts with "/". Windows: a drive letter and ":\\" or ":/", or
    "\\\\"; a single leading "/" is relative there. rules: plat.UNIX or plat.WINDOWS, the running system's when not given."""
    if isinstance(p, bytes):
        p = p.decode('utf-8', 'surrogateescape')
    if (rules or plat.rules()) == plat.WINDOWS:
        import re      # here: only a path judged by Windows rules pays for it (the eca guard hook loads this module before every command)
        return re.match(WINDOWS_ABS, p) is not None
    return p.startswith('/')


def under(p, folder, rules=None):
    """True when p is folder or inside it, by the names alone (nothing is resolved). Windows: "\\" counts as "/", and names that
    differ only in letter case are the same."""
    if (rules or plat.rules()) == plat.WINDOWS:
        p, folder = (x.replace('\\', '/').lower() for x in (p, folder))
    return p == folder or p.startswith(folder.rstrip('/') + '/')


def is_name(s, rules=None):
    """True when s is one name: not empty, not "." or "..", no separator in it. Windows: also none that it reads as something else: with
    a ":" (a drive, a stream) or one of <>"|?*, with a control character, ending in "." or a space (it drops them), or a device (NUL, COM1.txt)."""
    if s in ('', '.', '..') or '/' in s:
        return False
    if (rules or plat.rules()) != plat.WINDOWS:
        return True
    import re
    return not re.search(WINDOWS_ODD, s) and not re.match(WINDOWS_DEVICE, s)


def parts(p, rules=None, dots=False):
    """The names in p (text), one after another, empty ones left out, ".." kept; "." left out too unless dots is true. Windows: cut at
    "\\" too; the drive is not a name: cut it off first (head). rules: plat.UNIX or plat.WINDOWS, the running system's when not given."""
    if (rules or plat.rules()) == plat.WINDOWS:
        p = p.replace('\\', '/')
    return [n for n in p.split('/') if n and (dots or n != '.')]


def head(p, rules=None):
    """What stands in p (text) before its first name, as written; "" for a relative path. unix: "/" or "". Windows: a drive with or
    without a separator ("C:\\", "C:"), one separator, a share of a host, or a device prefix ("\\\\?\\C:\\", "\\\\.\\"). So head(p) and not
    is_abs(p) is a path that is neither relative nor whole. rules: as in parts."""
    if (rules or plat.rules()) == plat.WINDOWS:
        import re
        return re.match(WINDOWS_HEAD, p).group()
    return '/' if p.startswith('/') else ''


def elsewhere(p, rules=None):
    """True when p (text) names a share of a host or a device, so that opening it may reach another machine. Windows: it starts
    with two separators of either kind, or with "\\??\\". unix: always False. rules: as in parts."""
    if (rules or plat.rules()) != plat.WINDOWS:
        return False
    s = p[:4].replace('/', '\\')
    return s == '\\??\\' or s[:2] == '\\\\'


def is_root(p, rules=None):
    """True when nothing is above p. unix: "/" as written, nothing else. Windows: a drive and its separator, or a share of a host."""
    if (rules or plat.rules()) == plat.WINDOWS:
        import re
        return isinstance(p, str) and re.fullmatch(WINDOWS_ROOT, p) is not None
    return p == '/'
