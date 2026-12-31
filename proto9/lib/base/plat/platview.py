# platview.py: what can be seen of processes: which there are, what each is and uses, its arguments and environment; the face of the family "view", imports only plat.
import plat

# The functions that never raise catch OSError and ImportError: a backend that cannot be loaded now (no free descriptor) is "cannot tell" too; NotHere is an OSError.


class Row:
    """What row(pid) saw of one process. parent: the parent's pid, 0 at the top. start: its start time, a value that is only
    compared, and that JSON keeps: text of decimal digits (the greater, the younger), the very text platproc.ident gives.
    zombie: ended and not reaped yet; always False where there are none. age: seconds since it started. cpu: the CPU time of
    the process and of its ended children it reaped, whole microseconds. cpu_ended: of cpu only the part of those ended
    children, whole microseconds; 0 where the system does not give a parent the CPU of its ended children."""

    __slots__ = ('parent', 'start', 'zombie', 'age', 'cpu', 'cpu_ended')

    def __init__(self, parent, start, zombie, age, cpu, cpu_ended):
        """The six values in the order of the class's docstring; only row makes one."""
        self.parent, self.start, self.zombie = parent, start, zombie
        self.age, self.cpu, self.cpu_ended = age, cpu, cpu_ended


def pids(mine=False):
    """Every process there is now, zombies too -> a list of int, in no order that counts. mine: only those of this account;
    one that cannot be looked at is left out. OSError when they cannot be listed."""
    return plat.backend('view').pids(mine)


def row(pid):
    """What pid (an int, or its digits as text) is now -> a Row. OSError when it is gone or cannot be read; no other error."""
    return Row(*plat.backend('view').row(pid))


def memory(pid):
    """The memory of pid in bytes, what is resident less what is shared; 0 for a zombie. OSError when it cannot be read."""
    return plat.backend('view').memory(pid)


def children(pid):
    """The pids of the children of pid -> an iterable, to be walked once. It may be read while it is walked, so an OSError
    (gone, not to be read) can come after some were given: those count. It may be up to 0.1 s old."""
    return plat.backend('view').children(pid)


def can_measure():
    """Can children, memory and row be asked here -> bool. True when it cannot be told now: the calls after it say why.
    Never raises."""
    try:
        return plat.backend('view').can_measure()
    except (plat.NotHere, ImportError):
        return False
    except OSError:
        # it cannot be loaded now (no free descriptor): the look itself needs none, so this is no no
        return True


def tree(*pids):
    """-> [(pid, start)]: every live process below pids (their children, theirs, ...), whatever process group or session they
    moved to; no zombies, the pids themselves not counted. One whose parent ended and was handed on is no longer below it. start
    is the text of row(pid).start. [] when the processes cannot be listed; never raises."""
    try:
        return plat.backend('view').tree(pids)
    except (OSError, ImportError):
        return []


def parent(pid):
    """The parent of pid (a zombie too has one) -> int, 0 at the top, or None when it cannot be told. Never raises."""
    try:
        return plat.backend('view').parent(pid)
    except (OSError, ImportError):
        return None


def name_of(pid):
    """The name of pid -> bytes without a newline, as the system gives it; Linux cuts it at 15 bytes, maybe in the middle of a
    character. OSError when it cannot be read."""
    return plat.backend('view').name_of(pid)


def argv_text(pid, most=None):
    """The arguments of pid -> bytes, each word ended by NUL, as read: nothing added or cut; b'' for a zombie. most: at most
    that many bytes are read, so the last word may be cut. OSError when it cannot be read."""
    return plat.backend('view').argv_text(pid, most)


def env_text(pid, most=None):
    """The environment of pid -> bytes, each NAME=value ended by NUL, as the system gives it: as at the start (Linux) or as it
    is now; but the names AOS_... are always those of the start, when platproc.start or become started it. most: at most that
    many bytes are read. OSError when it cannot be read (another account's process, mostly)."""
    return plat.backend('view').env_text(pid, most)


def there(pid):
    """Is there a process pid -> bool; a zombie counts. True when it cannot be told now. Never raises."""
    try:
        return plat.backend('view').there(pid)
    except (plat.NotHere, ImportError):
        return False
    except OSError:
        # it cannot be loaded now (no free descriptor): the look itself needs none, so this is no no
        return True


def folder_in_use(path):
    """Is some process of this account using the folder path, as its cwd or with a file open in it -> bool. path is taken as
    given, not resolved; path itself and what is below it count. A process or a link that cannot be read is skipped. True when
    the processes cannot be listed."""
    return plat.backend('view').folder_in_use(path)


def boot_id():
    """Text that is compared together with a start time; None when it cannot be read. Never raises."""
    try:
        return plat.backend('view').boot_id()
    except (OSError, ImportError):
        return None
