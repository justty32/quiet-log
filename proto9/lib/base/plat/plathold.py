# plathold.py: a folder held, so that nothing inside it is reached through a link; the face of the family "hold", imports only errno, plat and platpath.
import errno

import plat
import platpath


def _one(name):
    """Before a name goes to the layer: it is one name (platpath.is_name), so it cannot lead out of the folder."""
    if not platpath.is_name(name):
        raise OSError(errno.EINVAL, 'not one name', name)


def hold(target, follow=False, any_kind=False, read=False):
    """-> a Held of the folder target now is. target: a path; or a descriptor, an open file or a Held, of which the Held
    is a second one (the given one stays open and the caller's). follow: a link as the last name of a path is followed
    (without it it is refused). any_kind: also what is no folder (a file, a link, a socket, a FIFO). read: the folder is
    opened to be listed, which needs r on it; without it a folder one may only enter is held too. read with any_kind:
    ValueError. NotADirectoryError without any_kind for what is no folder, a link too; OSError as the open raises it.
    A path that ends in a separator goes through a link as its last name, as the system does, whatever follow says (on
    Windows it is refused).

    A Held: what was checked is what is used, however the names change meanwhile. .kind is 'dir', 'file', 'link', 'sock',
    'fifo' or 'other' and never changes; .link is the text of a link, else None. stat() -> os.stat_result of the thing now;
    mount() -> a value equal for two things on one mount, None where it cannot be told; let_me_in() gives this user r, w
    and x on a thing of theirs that lacks one; fileno(); detach() gives the descriptor away; close(), twice is fine, also
    by "with". After close() or detach() a use raises OSError(EBADF). Nothing closes a Held by itself.
    platfile.mine() and private_why() take a Held. platfile.make_private() is not for a Held: give it an open file.
    Close a Held before a folder ABOVE it is renamed; the folder itself may be renamed or removed while held."""
    if read and any_kind:
        raise ValueError('a folder to be listed cannot be of any kind')
    return plat.backend('hold').hold(target, follow, any_kind, read)


def step(held, name, create=False, mode=0o700, folder=False, read=False):
    """-> a Held of name inside the folder held, never following: a link is held as itself. name: one name, or "..",
    which goes up. create: what is not there is made a folder (mode, less the umask); one that appears meanwhile is taken.
    folder: it must be a folder, else NotADirectoryError, for a link too; read: as folder, and opened to be listed.
    OSError(EINVAL, 'not one name', name); FileNotFoundError and other OSError as the system raises them, naming name."""
    if name != '..':
        _one(name)
    return plat.backend('hold').step(held, name, create, mode, folder, read)


def stat_in(held, name):
    """-> os.stat_result of name in the folder held; of a link, the link's own."""
    _one(name)
    return plat.backend('hold').stat_in(held, name)


def open_in(held, name, how, private=False, mode=0o666, exact=False):
    """-> a binary file, unbuffered, close-on-exec, of the plain file name in the folder held. how, private, mode and the
    refusals: as platfile.open_plain, a link never followed; but the file waits as any file does (no O_NONBLOCK). exact:
    the file gets exactly mode (0600 when private) whatever the umask; only with how 'new', else ValueError. A socket,
    or a FIFO opened only to write, is refused with the system's ENXIO, not EINVAL."""
    _one(name)
    if exact and how != 'new':
        raise ValueError('an exact mode is only for a file that is made here')
    return plat.backend('hold').open_in(held, name, how, private, mode, exact)


def open_held(target, how):
    """-> a binary file of the very thing target holds (a Held or an open file); no name is looked up again, so it works
    also after the name is gone. how: 'r', 'rw', 'a' or 'add' (else ValueError), as platfile.open_plain, but nothing is
    made and the file waits as any file does. A held link: OSError ELOOP; a folder: IsADirectoryError; anything else that
    is no plain file: OSError(EINVAL, 'not a plain file', name); but a socket, or a FIFO opened only to write, is refused
    with the system's ENXIO."""
    if how not in ('r', 'rw', 'a', 'add'):
        raise ValueError('no way to open a held thing is named %r' % (how,))
    return plat.backend('hold').open_held(target, how)


def names_in(held, limit=None):
    """-> the names in the folder held, a list in the order the system gives them, without "." and "..". limit: at most
    that many, and no more are read; 0 gives none. A folder held without read is opened for this and needs r."""
    return plat.backend('hold').names_in(held, limit)


def remove_in(held, name, folder=False):
    """Takes the file or link name out of the folder held; with folder=True the empty folder name. The other kind is
    refused. OSError as os.unlink or os.rmdir raises it. On Windows one that another program has open is tried again for up to 2 s."""
    _one(name)
    plat.backend('hold').remove_in(held, name, folder)


def move_in(a, name_a, b, name_b):
    """name_a in the folder a becomes name_b in the folder b, in one file system, taking the place of what is there as
    os.rename does; a link is moved itself. On Windows one that another program has open is tried again for up to 2 s; and a
    move to another folder inside a box goes by the path b has now."""
    _one(name_a)
    _one(name_b)
    plat.backend('hold').move_in(a, name_a, b, name_b)


def link_in(held, name, target):
    """A link name in the folder held that leads to target, whose text is kept as given. FileExistsError when name is
    there. On Windows, as platfile.make_link: a link to a folder is a junction and keeps the whole path; one to a file is made
    by the path held has now, or is NotHere."""
    _one(name)
    plat.backend('hold').link_in(held, name, target)


def copy_mode(src, dst, times=False):
    """dst gets the mode of src (set-user and set-group bits too), then with times its access and change times. Each a
    Held, an open file or a descriptor. Call it after writing: writing takes the set-user bit away. A held link as src or
    dst: OSError, nothing changed."""
    plat.backend('hold').copy_mode(src, dst, times)


def real(target):
    """-> the real path, now, of what target (a Held, an open file or a descriptor) holds. When the name is gone it is the
    old path and " (deleted)", which may be the name of something else: never open what this gives. On Windows it is
    then a path in a folder of the system."""
    return plat.backend('hold').real(target)


def path_of(held):
    """-> a path that another program can open and that reaches the very thing held, for as long as held is open and in
    a process that has its descriptor. On Windows only the path it has now: who opens it later opens what is there then."""
    return plat.backend('hold').path_of(held)
