# kerncopy.py: an instance copied to another file system for `kernel rm --mv` (kernmv.py): beside its new place first, held against the original.
# A bind mount counts as another file system for rename, so a kernel shut in comes here for nearly every folder outside its own root.
# Nothing here changes the original. The copying is cp's: hard links, links as links, sockets, FIFOs, holes, modes and times are kept.
import io, os, select, stat, subprocess, tempfile

import aos_box
import kernfd
from kernexec import shown
import platfile
import platproc

STOPPING = 'this kernel is stopping'
BLOCK = 1 << 20
COARSE = 2 * 10 ** 9      # ns: some file systems keep times no finer than this


class Differs(Exception):
    """The copy is not (or not yet) as good as the original: English, one line."""


def _run(argv, stopping):
    """argv to its end; Differs with its first complaint, and it is ended there: what comes after is more of the same."""
    p = subprocess.Popen(platproc.argv_of(argv[0], argv[1:]), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env={**os.environ, 'LC_ALL': 'C'})
    try:
        while not select.select([p.stderr], [], [], 0.2)[0]:
            if stopping():
                raise Differs(STOPPING)
        said = p.stderr.readline(4096).decode(errors='replace').strip()
        if said:
            raise Differs(shown(said))
        if p.wait():
            raise Differs(f'{argv[0]} ended with {p.returncode}')
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()
        p.stderr.close()


def _mount_in(root):
    """A mount point in the folder root (its real path), or ''."""
    real = os.fsencode(os.path.realpath(root))
    with open('/proc/self/mountinfo', 'rb') as fh:
        for row in fh:
            at = row.split()[4]
            for esc, c in ((b'\\040', b' '), (b'\\011', b'\t'), (b'\\012', b'\n'), (b'\\134', b'\\')):
                at = at.replace(esc, c)
            if at == real or at.startswith(real + b'/'):
                return os.fsdecode(at)
    return ''


def _things(root):
    """Everything in root, itself as '': {path from root: (mode, size or a link's text, mtime, the first name of the same file)}."""
    found, first, todo = {}, {}, ['']
    while todo:
        rel = todo.pop()
        p = os.path.join(root, rel) if rel else root
        st = os.lstat(p)
        m = st.st_mode
        link = stat.S_ISLNK(m)
        found[rel] = (stat.S_IFMT(m) if link else m, platfile.read_link(p) if link else st.st_size if stat.S_ISREG(m) else None,
                      None if link else st.st_mtime_ns, rel if stat.S_ISDIR(m) else first.setdefault((st.st_dev, st.st_ino), rel))
        if stat.S_ISDIR(m):
            todo += sorted(os.path.join(rel, n) for n in os.listdir(p))
    return found


def _same_bytes(a, b, stopping):
    with io.BufferedReader(platfile.open_plain(a)) as x, io.BufferedReader(platfile.open_plain(b)) as y:
        while True:
            if stopping():
                raise Differs(STOPPING)
            s = x.read(BLOCK)
            if s != y.read(BLOCK):
                return False
            if not s:
                return True


def compare(old, new, stopping=lambda: False):
    """Differs unless new holds what old does: names, kinds, modes, times, link texts, which names are one file, and every byte."""
    a, b = _things(old), _things(new)
    for rel in sorted(a.keys() | b.keys()):
        x, y = a.get(rel), b.get(rel)
        at = shown(rel or '.')
        if x is None or y is None:
            raise Differs(f'the copy is not the same: {at} is only in the {"copy" if x is None else "original"}')
        if x[0] != y[0]:
            raise Differs(f'the copy is not the same: {at} has mode {y[0]:o}, not {x[0]:o}')
        if x[1] != y[1] or x[3] != y[3] or (x[2] is not None and abs(x[2] - y[2]) >= COARSE):
            raise Differs(f'the copy is not the same: {at} has another ' + ('size or link text' if x[1] != y[1] else 'hard link' if x[3] != y[3] else 'time'))
        if stat.S_ISREG(x[0]) and x[3] == rel and not _same_bytes(os.path.join(old, rel), os.path.join(new, rel), stopping):
            raise Differs(f'the copy is not the same: {at} has other bytes')


def copy(old, up, i, boxed, stopping):
    """The instance old (of proc i) copied to a new folder in the folder up. boxed: it is of a proc shut in, so the copy carries the
    mark ns/kept from its first file on. -> (the copy's path or '' when none was made, '' or why it is no good; the caller drops it then)."""
    part = ''
    try:
        at = _mount_in(old)
        if at:
            return '', f'{shown(at)} is a mount point'
        part = tempfile.mkdtemp(prefix=f'{i[:60]}.part-', dir=up)
        if boxed:
            os.mkdir(os.path.join(part, 'ns'), 0o700)
            platfile.open_plain(os.path.join(part, 'ns', aos_box.KEPT), 'new', private=True).close()
        _run(['cp', '-aT', '--', old, part], stopping)
        _run(['sync', '-f', '--', part], stopping)      # a disk that fails only when it writes says so here
        compare(old, part, stopping)
        return part, ''
    except (Differs, OSError) as x:
        return part, str(x)


def drop(path):
    """The copy at path deleted. -> '' or why what is left of it could not be."""
    try:
        kernfd.remove(os.path.dirname(path), os.path.basename(path))
    except FileNotFoundError:
        pass
    except (OSError, kernfd.LinkError) as x:
        return str(x)
    return ''
