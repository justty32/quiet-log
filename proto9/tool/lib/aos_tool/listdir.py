"""listdir: the body of list_dir: lists what is in a folder, one line each, "name TAB kind TAB detail": the size of a file, where a link points and what is there.

Arguments: path (default "." = the cwd), depth (levels down, default 1, at most 10; a folder behind a link is not entered, so there
is no going round in circles), offset, limit (default 200).
The first line is `[folder] <path> (<absolute path>), N entries`; the part in brackets only for a relative path, so that the model
learns where the cwd is. Names are in character order, depth first: what is in a folder follows it, named by relative path (a/b).
Past limit it prints `[more] i to j of N shown; next: "offset": k`, as json_ls does. One call walks at most WALK_MAX entries; past
that the count is "N+" and the model is told to list further down.
Any folder may be listed, as with read_file; a hung mount is caught by the limit in fsguard. Names that start with a dot are listed
too: .exec, .aosm and .sock mean something in aos."""
import os
import stat

from aos_tool import fsguard
from aos_tool.fsguard import Fail
from aos_tool.layer import platfile

LIMIT, DEPTH_MAX, WALK_MAX = 200, 10, 5000


def row(dirpath, name, rel):
    """The line of one entry, and whether it is a folder to go into."""
    p = os.path.join(dirpath, name)
    try:
        st = os.lstat(p)
    except OSError as e:
        return "%s\t?\t(%s)" % (rel, e.strerror), False
    k = fsguard.kind(st.st_mode)
    if k == "file":
        return "%s\tfile\t%d bytes" % (rel, st.st_size), False
    if k == "link":
        try:
            to = platfile.read_link(p)
        except OSError:
            to = "?"
        if to is None:
            to = "?"
        try:
            there = fsguard.kind(os.stat(p).st_mode)
        except OSError:
            there = "missing"
        return "%s\tlink\t-> %s (%s)" % (rel, to, there), False
    return "%s\t%s" % (rel, k), k == "folder"


def walk(dirpath, prefix, depth, rows):
    """Add the entries of dirpath to rows, going down while depth > 1. Returns True when it stopped at WALK_MAX."""
    names = sorted(os.listdir(dirpath))
    for name in names:
        if len(rows) >= WALK_MAX:
            return True
        rel = prefix + name
        line, down = row(dirpath, name, rel)
        rows.append(line)
        if down and depth > 1:
            try:
                if walk(os.path.join(dirpath, name), rel + "/", depth - 1, rows):
                    return True
            except OSError as e:
                rows[-1] += "\t(cannot look inside: %s)" % (e.strerror or e)
    return False


def work(a):
    path = a.get("path", ".")
    fsguard.check_path(path)
    depth, offset, cap = a.get("depth", 1), a.get("offset", 0), a.get("limit", LIMIT)
    if depth > DEPTH_MAX:
        raise Fail("ArgumentsBad", "depth must be at most %d" % DEPTH_MAX)
    try:
        st = os.stat(path)
    except FileNotFoundError:
        raise fsguard.missing(path)
    except NotADirectoryError:
        raise Fail("NotAFolder", "%s: a step on the way is a file, not a folder" % path)
    if stat.S_ISREG(st.st_mode):
        raise Fail("NotAFolder", '%s is a file (%d bytes), not a folder; read_file with "path": "%s" reads it'
                   % (path, st.st_size, path))
    if not stat.S_ISDIR(st.st_mode):
        raise Fail("NotAFolder", "%s is a %s, not a folder" % (path, fsguard.kind(st.st_mode)))
    rows = []
    full = walk(path, "", depth, rows)
    total = "%d%s" % (len(rows), "+" if full else "")
    where = "" if os.path.isabs(path) else " (%s)" % os.path.abspath(path)
    out = ["[folder] %s%s, %s entries" % (path, where, total)]
    shown = rows[offset:offset + cap]
    out += shown
    if offset and offset >= len(rows) and rows:
        out.append('[none] "offset" %d is past the last entry (%d entries, offset 0 to %d)'
                   % (offset, len(rows), len(rows) - 1))
    elif offset + cap < len(rows):
        out.append('[more] %d to %d of %s shown; next: "offset": %d'
                   % (offset, offset + len(shown) - 1, total, offset + len(shown)))
    elif full:
        out.append('[more] the listing stopped at %d entries; list a folder further down, or give a smaller "depth", '
                   "to see the rest" % WALK_MAX)
    return "\n".join(out)


def main(here):
    fsguard.run("list_dir", here, work)
