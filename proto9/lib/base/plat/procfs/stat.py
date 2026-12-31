# stat.py: /proc/<pid>/stat and comm read as bytes, the one reader of them for the posix backends of proc and view.
import errno, os


def words(pid):
    """The words of /proc/<pid>/stat after the name (0 state, 1 parent, 3 session, 19 start time). OSError: it is gone, or not
    to be read. Read as bytes: the name is cut at 15 bytes, maybe in the middle of a character."""
    with open(f'/proc/{pid}/stat', 'rb') as fh:
        f = fh.read().rpartition(b')')[2].decode('ascii').split()
    if not f:
        raise ProcessLookupError(errno.ESRCH, os.strerror(errno.ESRCH))
    return f


def name(pid):
    """The name of pid as bytes, without the newline. OSError as above."""
    with open(f'/proc/{pid}/comm', 'rb') as fh:
        return fh.read().rstrip(b'\n')


def live(pid):
    """(parent pid, start time) of the live process pid, or None (gone, a zombie)."""
    try:
        f = words(pid)
        return None if f[0] == 'Z' else (int(f[1]), f[19])
    except (OSError, ValueError, IndexError):
        return None


def below(*pids):
    """-> [(pid, start time)]: every live process below pids (their children, theirs, ...), whatever process group or
    session they moved to. One that was handed over to init (its parent ended) is no longer below it. No /proc: []."""
    kids = {}
    try:
        names = os.listdir('/proc')
    except OSError:
        return []
    for n in names:
        if n.isdigit():
            st = live(int(n))
            if st:
                kids.setdefault(st[0], []).append((int(n), st[1]))
    out, todo, seen = [], list(pids), set(pids)
    while todo:
        for c in kids.get(todo.pop(), ()):
            if c[0] not in seen:      # each once: /proc is read pid by pid, a pid given out again may look like a loop
                seen.add(c[0])
                out.append(c)
                todo.append(c[0])
    return out
