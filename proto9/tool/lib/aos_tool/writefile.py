"""writefile: the body of write_file: writes content to path, only under the cwd (an agent's work folder) and under the folders given to it.

The folders given to it: for an agent that is shut in, the rw folders of its list; and those named when the tool was added
(agent tools add -- <this folder> /a /b).

How it is kept from writing elsewhere: never by comparing string prefixes. It opens the cwd and walks path one step at a time, each
opened with O_NOFOLLOW under the folder opened before. At a link it reads the target itself and puts those steps in front of the rest
(an absolute target must be under a folder it may write, else it is refused), so every hop is checked; a ".." above the folder is
refused unless it lands in another writable one.
It walks twice: the first time only looks (a missing folder is taken as there, not made), and only when all of that passed does the
second make folders and write. So a refused call leaves nothing behind.
The last step is opened with O_NOFOLLOW too. replace writes a temporary file in the same folder and renames it over the old one: the
directory entry changes, not a file that other hard links share. append refuses a file that has other hard links.
It also never writes into this agent's own folder (AOS_AGENT_SELF), which holds its state and is the cwd of an agent started without --cwd.

mode: new (default; when the file exists nothing is written, and the model is told to use replace or append), replace (all of it),
append (at the end); the last two make a file that is not there. Missing folders are always made (0777 less the umask), and the
answer names them."""
import os
import stat
import sys

from aos_tool import fsguard, nsrecord
from aos_tool.fsguard import Fail
from aos_tool.layer import platpath
from platpath import under  # noqa: F401

MAXLINKS = 40           # as the OS does: more links than this on one path count as a loop
DIRFLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


def show(at, name):
    return at + "/" + name if at else name


def roots():
    """The writable folders: [(name as written, real path)], the cwd first; then, for an agent that is shut in, the rw folders of its list
    (nsrecord); then those given when this tool was added (agent tools add -- <this folder> /a /b). Not counted: what is no folder (a
    file, a device, not there), what is inside the agent's own folder, and a path with a link on the way that lies in a writable folder
    (the agent could have changed that link to point outside)."""
    cwd = os.getcwd()
    more = sys.argv[1:]
    for p in more:
        if not platpath.is_abs(p):
            raise Fail("ToolBad", "this tool was added with %s, which is not an absolute path; add it again: agent tools add -- "
                       "<the tool's folder> /a/folder..." % p)
    try:
        rec = nsrecord.read()
        more = (nsrecord.rw_paths(rec) if rec else []) + more
    except nsrecord.Missing as e:
        raise Fail("ToolBad", "%s; nothing was written" % e)
    more = [(p, os.path.realpath(p)) for p in map(os.path.normpath, more)]
    out = [(cwd, cwd)]
    if more:
        try:
            box = nsrecord.lib("nsinner")
        except nsrecord.Missing as e:
            raise Fail("ToolBad", "%s; nothing was written" % e)
        can = [cwd] + [real for _, real in more]
        out += [(p, real) for p, real in dict.fromkeys(more)
                if os.path.isdir(real) and (p, real) != out[0] and not box.moved_by(p, can) and not box.within(real, nsrecord.me())]
    return out


def only(rs):
    """For the errors: where it may write."""
    more = [n for n, _ in rs[1:]]
    return "write_file writes only under the cwd" + (" %s and under %s" % (rs[0][1], ", ".join(more)) if more else "")


def _at(names, p):
    """The real folder of the writable folder named p, compared as this system compares names; None when there is none."""
    return next((real for n, real in names.items() if under(n, p) and under(p, n)), None)


def pick(rs, path):
    """Which writable folder the absolute path is in: (its real path, the steps left below it), or None. Only the steps before the first ".."
    are looked at, walk does the rest; when several fit, the deepest. Before a leading ".." comes a real path already walked, so going up is safe."""
    head = platpath.head(path)
    done, todo = [], platpath.parts(path[len(head):])
    best = None
    names = {}
    for n, real in rs:
        names.setdefault(n, real)
        names.setdefault(real, real)
    real = _at(names, head) or _at(names, head.rstrip(platpath.SEPS))      # a share given without its last separator
    if real:
        best = (real, list(todo))
    while todo and todo[0] != "..":
        done.append(todo.pop(0))
        real = _at(names, head + "/".join(done))
        if real:
            best = (real, list(todo))
    return best


def label(rs, root, at):
    """at (from root on) as the model should see it: relative under the cwd, absolute under any other folder."""
    return at if root == rs[0][1] else os.path.join(root, at) if at else root


def walk(path, rs, start, dry):
    """Walk down from start = (writable folder, steps). When a ".." or a link leaves the folder, go on from another writable folder if it lands
    in one, else refuse. Returns (root = the folder it ended in, fd of the last folder or None, its path from root, the file name, the
    file's lstat or None, the folders made, the fds to close).
    dry: missing folders are not made; the steps after one count as being in an empty folder (fd None)."""
    root, parts = start
    stack, made, links, via = [(os.open(root, DIRFLAGS), "")], [], 0, ""
    todo = parts[::-1] or ["."]
    say = lambda x: label(rs, root, x)

    def move(to):      # switch to to = (root, steps)
        close(stack)
        stack[:] = []
        stack.append((os.open(to[0], DIRFLAGS), ""))
        todo[:] = to[1][::-1] or ["."]
        return to[0]

    try:
        while True:
            c = todo.pop()
            last = not todo
            fd, at = stack[-1]
            if c in (".", ".."):
                if c == ".." and len(stack) == 1:
                    up = os.path.dirname(root)
                    while todo and todo[-1] in ("..", "."):
                        up = os.path.dirname(up) if todo.pop() == ".." else up
                    to = pick(rs, up + "/" + "/".join(todo[::-1]))
                    if to is None:
                        raise Fail("OutsideCwd", '%s: ".." goes above %s %s%s; %s'
                                   % (path, "the cwd" if root == rs[0][1] else "the folder", root, via, only(rs)))
                    root = move(to)
                    continue
                if c == "..":
                    old = stack.pop()[0]
                    if old is not None:
                        os.close(old)
                if last:
                    raise Fail("IsFolder", '%s is a folder; give a file path, e.g. "%s"' % (path, show(path.rstrip(platpath.SEPS), "out.txt")))
                continue
            if not platpath.is_name(c):
                raise Fail("PathBad", '%s: "%s" is not a name Windows keeps as written; give another name' % (path, c))
            st = None
            if fd is not None:
                try:
                    st = os.stat(c, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
            if st is not None and stat.S_ISLNK(st.st_mode):
                links += 1
                if links > MAXLINKS:
                    raise Fail("LinkLoop", "%s: more than %d links on the way (a link loop?)" % (path, MAXLINKS))
                to = os.readlink(c, dir_fd=fd)
                via = " (through the link %s -> %s)" % (say(show(at, c)), to)
                if platpath.head(to):
                    there = pick(rs, to + "/" + "/".join(todo[::-1]))
                    if there is None:
                        raise Fail("LinkOutside", "%s: the link %s points to %s, outside the cwd %s; write_file does not "
                                   "follow links out of the cwd%s" % (path, say(show(at, c)), to, rs[0][1],
                                                                      " and the folders given to it" if len(rs) > 1 else ""))
                    root = move(there)
                    continue
                todo.extend(platpath.parts(to, dots=True)[::-1] or ["."])
                continue
            if last:
                if st is not None and stat.S_ISDIR(st.st_mode):
                    raise Fail("IsFolder", '%s is a folder; give a file path, e.g. "%s"' % (path, show(path.rstrip(platpath.SEPS), "out.txt")))
                return root, fd, at, c, st, made, stack
            if st is None:
                if not dry:
                    os.mkdir(c, 0o777, dir_fd=fd)
                made.append(say(show(at, c)))
                stack.append((None if dry else os.open(c, DIRFLAGS, dir_fd=fd), show(at, c)))
                continue
            if not stat.S_ISDIR(st.st_mode):
                raise Fail("NotAFolder", "%s: %s is a %s, not a folder" % (path, say(show(at, c)), fsguard.kind(st.st_mode)))
            stack.append((os.open(c, DIRFLAGS, dir_fd=fd), show(at, c)))
    except BaseException:
        close(stack)
        raise


def close(stack):
    for fd, _ in stack:
        if fd is not None:
            os.close(fd)


def same(fd, folder):
    """Whether fd is folder itself (also when it was reached under another name)."""
    try:
        return fd is not None and os.path.samestat(os.fstat(fd), os.stat(folder))
    except OSError:
        return False


def put(fd, data):
    while data:
        data = data[os.write(fd, data):]


def write(fd, name, st, mode, data):
    """Do the writing; returns (size afterwards, size before or None)."""
    if st is not None and not stat.S_ISREG(st.st_mode):
        raise Fail("NotAFile", "it is a %s, not a plain file" % fsguard.kind(st.st_mode))
    if st is None or mode == "new":
        f = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666, dir_fd=fd)
        try:
            put(f, data)
        finally:
            os.close(f)
        return len(data), None
    if mode == "append":
        f = os.open(name, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW, dir_fd=fd)
        try:
            if os.fstat(f).st_nlink > 1:
                raise Fail("HardLinked", 'it has other hard links (maybe outside the cwd); write_file appends only to a '
                           'file with one link; "mode": "replace" writes a new file in its place')
            put(f, data)
            return os.fstat(f).st_size, st.st_size
        finally:
            os.close(f)
    tmp = ".%s.write_file-%d" % (name, os.getpid())
    f = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        try:
            put(f, data)
            os.fchmod(f, stat.S_IMODE(st.st_mode))
        finally:
            os.close(f)
        os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=fd)
        except OSError:
            pass
        raise
    return len(data), st.st_size


def work(a):
    path, content, mode = a["path"], a["content"], a.get("mode", "new")
    fsguard.check_path(path)
    rs = roots()
    cwd = rs[0][1]
    start = pick(rs, path) if platpath.head(path) else (cwd, platpath.parts(path, dots=True))
    if start is None:
        raise Fail("OutsideCwd", '%s is not under the cwd %s; %s: give a path relative to the cwd, e.g. "out.txt"' % (path, cwd, only(rs)))
    if path.endswith(tuple(platpath.SEPS)):
        raise Fail("IsFolder", '%s ends with "/"; give a file path, e.g. "%s"' % (path, show(path.rstrip(platpath.SEPS), "out.txt")))
    me = nsrecord.me()
    for dry in (True, False):
        root, fd, at, name, st, made, stack = walk(path, rs, start, dry)
        try:
            real = os.path.join(root, show(at, name))
            if me and (under(real, me) or any(same(f, me) for f, _ in stack)):
                raise Fail("OwnBody", "%s is inside this agent's own folder %s, which holds the agent's state; write_file "
                           "does not write there. Ask for a work folder (the cwd: kernel exec --cwd, or X cwd set)" % (path, me))
            if dry:
                if st is not None and stat.S_ISREG(st.st_mode) and mode == "new":
                    raise Fail("Exists", '%s is already there (%d bytes); give "mode": "replace" to write over it, or '
                               '"mode": "append" to add to its end' % (path, st.st_size))
                if st is not None and not stat.S_ISREG(st.st_mode):
                    raise Fail("NotAFile", "%s is a %s, not a plain file" % (path, fsguard.kind(st.st_mode)))
                continue
            try:
                size, was = write(fd, name, st, mode, content.encode("utf-8"))
            except Fail as e:
                raise Fail(e.code, "%s: %s" % (path, e.reason))
            except FileExistsError:
                raise Fail("Exists", '%s appeared just now; give "mode": "replace" or "append"' % path)
        finally:
            close(stack)
    note = " (made folder %s)" % ", ".join(made) if made else ""
    n = len(content.encode("utf-8"))
    if was is None:
        return "wrote %s: %s, a new file%s" % (path, nbytes(n), note)
    if mode == "append":
        return "appended %s to %s: now %s" % (nbytes(n), path, nbytes(size))
    return "wrote %s: %s, in place of the old %s" % (path, nbytes(n), nbytes(was))


def nbytes(n):
    return "1 byte" if n == 1 else "%d bytes" % n


def main(here):
    fsguard.run("write_file", here, work)
