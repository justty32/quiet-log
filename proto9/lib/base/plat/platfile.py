# platfile.py: replacing, removing and locking files others may hold open, links, rights and plain opens; the face of the family "file", imports only errno and plat.
import errno

import plat

# the errno of open_plain for what is no plain file (EISDIR: a folder), for callers that say the same for both
NOT_PLAIN = (errno.EINVAL, errno.EISDIR)


def open_plain(path, how='r', follow=False, private=False, mode=0o666):
    """path, a plain file and nothing else -> a binary file, unbuffered, close-on-exec; one read or write may do less than
    asked. how: 'r' read; 'rw' read and write anywhere, made when missing, never emptied; 'w' write, made or emptied; 'a' read,
    and write at the end, made when missing; 'add' write at the end of one that is there; 'new' write one that is made here;
    'touch' made when missing, nothing written. follow=False refuses a link (OSError ELOOP). mode: of a file it makes, less the
    umask; private: 0600, one that is there is not changed. It never waits on a FIFO and never takes a terminal. A folder:
    IsADirectoryError; anything else that opened and is no plain file: OSError(EINVAL, 'not a plain file', path); a pointer
    file (platchan) is a plain file and is opened.
    On Windows others may still read, write, replace and remove it; one that is being removed or is held alone by another
    program is tried again for up to 2 s, then PermissionError; what 'a' and 'add' opened cannot be truncated; private, or a
    mode that gives others nothing: made for this user alone, any other mode says nothing."""
    return plat.backend('file').open_plain(path, how, follow, private, mode)


def replace(new, path):
    """The file new takes the place of path, whole or not at all, in one file system. OSError as os.replace raises it.
    On Windows a file another program has open may refuse it: tried again for up to 2 s, then PermissionError, nothing done."""
    plat.backend('file').replace(new, path)      # asked at the call, not at import: many programs load this and never call


def remove(path):
    """Takes a file or a link away. OSError as os.remove raises it; IsADirectoryError for a folder.
    On Windows a file another program has open may refuse it: tried again for up to 2 s, then PermissionError, nothing done."""
    plat.backend('file').remove(path)


def lock(target, shared=False, wait=True, mode=0o600, follow=True):
    """A lock between processes -> a Lock (release(), or "with"), or None when wait is false and another holds it.
    target: a path, a descriptor or an open file. A path is opened to read and write, made when missing with mode less the
    umask, never emptied; follow=False refuses a link; release closes it. What the caller gave is left open. The lock ends
    with the process and no program it starts keeps it. OSError when the target cannot be opened or locked.
    On Windows a mode that gives others nothing makes a new file private, any other says nothing; and a second lock on the
    same descriptor waits for the first."""
    return plat.backend('file').lock(target, shared, wait, mode, follow)


def make_link(target, path):
    """path leads to target, whose text is kept as given. FileExistsError when path is there; OSError as os.symlink raises it.
    NotHere where links to a folder (link-dir) or to a file (link-file) cannot be made; what is not there counts as a file.
    On Windows a link to a folder may be a junction: read_link then gives the whole path, not the text given."""
    plat.backend('file').make_link(target, path)


def read_link(path):
    """Where the link at path leads; None when path is no link. OSError when path is not there or cannot be read."""
    return plat.backend('file').read_link(path)


def is_link(path):
    """A link (on Windows also a junction). Never raises."""
    return plat.backend('file').is_link(path)


def make_private(target):
    """Only this user can use target afterwards: 0600 for a file, 0700 for a folder. target: a path, a descriptor or an open
    file. By path a link is refused (OSError ELOOP) and a mode that is right already is left alone. Raises OSError.
    On Windows its access list becomes this user alone; what is in a folder and has no list of its own goes with it. In a box
    Windows keeps the list as it was: PermissionError when others have rights by it; what is made private there stays so."""
    plat.backend('file').make_private(target)


def private_why(target, strict=False, owner=True, follow=False):
    """'' when target is this user's alone, else why not: "owner uid N" or "mode NNN". Plain: another owner, or others can
    write. strict: group or others have any right at all. owner=False does not ask whose it is. follow: for a path, look at
    what a link leads to; it means nothing for a descriptor or an open file. OSError when it cannot be looked at.
    On Windows by its access list: "owner WHO" or "rights for WHO"; the system and its administrators are not asked, as root."""
    return plat.backend('file').private_why(target, strict, owner, follow)


def mine(target):
    """It belongs to this user; a link at a path is not followed. OSError when it cannot be looked at."""
    return plat.backend('file').mine(target)


def user_tag():
    """This user in a file name."""
    return plat.backend('file').user_tag()
