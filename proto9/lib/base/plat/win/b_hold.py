# b_hold.py: the family "hold" on Windows: a folder held by an open handle, and what is done in it starting at the handle, as plathold says it.
import errno
import msvcrt
import os
import stat

import plat
import platpath

F = plat.part('win', 'b_file')
R = plat.part('win', 'rel')
KINDS = {0x80000023: 'sock', 0x80000024: 'fifo', 0x80000025: 'other', 0x80000026: 'other'}      # the files of WSL that are no plain ones, by their tag
LEVEL = ('st_mode', 'st_ino', 'st_dev', 'st_nlink', 'st_uid', 'st_gid', 'st_size')      # what stat_result takes by its place
HOW = {F.CREATE_NEW: R.CREATE, F.OPEN_EXISTING: R.OPEN, F.OPEN_ALWAYS: R.OPEN_IF}


def caps():
    return {plat.HELD: ''}


class Held:
    """A file system object held by a handle that lets others do all; its descriptor is a normal one of python. Others may rename
    or remove it: it stays this one. A folder above it cannot be renamed meanwhile. .kind and .link never change: a junction is
    'link', its text the whole path; a pointer file (platchan) is 'file', as on Linux."""

    def __init__(self, h, name, read=False):
        """Takes the handle h over (it is closed when this fails). name: what errors call it, or None: its real path then."""
        self._name, self._read, self._fd = name, read, None
        try:
            attributes, self._tag = _tag(h)
            self.kind = _kind(h, attributes, self._tag)
            self.link = R.link_text(h) if self.kind == 'link' else None
        except BaseException as e:
            R.k.CloseHandle(h)
            if isinstance(e, OSError):
                e.filename = name
            raise
        self._fd = F._descriptor(h, os.O_RDONLY)

    def fileno(self):
        if self._fd is None:
            raise R.said(errno.EBADF)
        return self._fd

    def detach(self):
        fd = self.fileno()
        self._fd = None
        return fd

    def close(self):
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)

    def __enter__(self):
        self.fileno()
        return self

    def __exit__(self, *_):
        self.close()

    def stat(self):
        """As os.lstat gives it, but a junction is a link here too."""
        st = os.fstat(self.fileno())
        if self.kind != 'link':
            return st
        more = {n: getattr(st, n) for n in dir(st) if n.startswith('st_') and n not in LEVEL}
        return os.stat_result((stat.S_IFLNK | 0o777,) + tuple(st)[1:], dict(more, st_reparse_tag=self._tag))

    def mount(self):
        """The volume it is on. A volume shown in a folder is a link here, so what is reached step by step stays on one."""
        return os.fstat(self.fileno()).st_dev

    def let_me_in(self):
        """Nothing: no mode keeps the owner out here."""
        self.fileno()


def _tag(h):
    """(attributes, reparse tag) of what is open at h; a device has neither."""
    return F._tag(h) if F.k.GetFileType(h) == F.ON_DISK else (0, 0)


def _kind(h, attributes, tag):
    if tag & F.NAMES_ANOTHER:
        return 'link'
    if tag in KINDS:
        return KINDS[tag]
    if attributes & stat.FILE_ATTRIBUTE_DIRECTORY:
        return 'dir'
    return 'file' if F.k.GetFileType(h) == F.ON_DISK else 'other'


def _handle(target):
    return msvcrt.get_osfhandle(target if isinstance(target, int) else target.fileno())


def _name(target):
    """What errors call target: the name it was got by, else its path now."""
    if isinstance(target, Held) and target._name is not None:
        return target._name
    try:
        return real(target)
    except OSError:
        return None


def _again(target, access):
    """A handle of the very thing target holds, with other rights; errors name target."""
    h = _handle(target)
    try:
        return R.opened(h, '', access)
    except OSError as e:
        e.filename = _name(target)
        raise


def _tried(do):
    """do(), again for up to 2 s while another program has it alone or it is being removed; what is still going then counts as gone."""
    try:
        return F._patient(do, lambda e: getattr(e, 'soon', False))
    except PermissionError as e:
        if getattr(e, 'going', False):
            raise R.said(errno.ENOENT, e.filename) from None
        raise


def _same(h, other):
    """What is open at the two handles is one file."""
    ids = []
    for x in (h, other):
        with Held(R.opened(x, '', 0), None) as t:
            ids.append(os.fstat(t.fileno()))
    return os.path.samestat(*ids)


def _through(h, again, name):
    """h, opened as itself; when its file system must see to it first (a file kept online, say) the handle of again(), which is no link."""
    tag = _tag(h)[1]
    if not tag or tag & F.NAMES_ANOTHER or tag in KINDS:
        return h
    new = None
    try:
        new = again()
        if not _same(h, new):      # changed for a link since
            R.k.CloseHandle(new)
            raise R.said(errno.ELOOP, name)
        return new
    finally:
        R.k.CloseHandle(h)


def _folder(held):
    """held, when it is a folder; else it is closed and refused."""
    if held.kind != 'dir':
        name = _name(held)
        held.close()
        raise R.said(errno.ENOTDIR, name)
    return held


# ----- holding -----

def hold(target, follow, any_kind, read):
    access = R.LIST if read else 0
    if isinstance(target, (str, bytes, os.PathLike)):
        def by_path(flags):
            return F._open(target, access | R.LOOK | R.SYNC, F.OPEN_EXISTING, F.AS_FOLDER | flags)
        held = Held(by_path(0) if follow else _through(by_path(F.NOT_THROUGH), lambda: by_path(0), target), target, read)
    else:
        held = Held(_again(target, access), target._name if isinstance(target, Held) else None, read)
    return held if any_kind else _folder(held)


def _up(held, read):
    """The folder above held. By its path of now, so the two are looked at again: held must be in it under its name."""
    for _ in range(20):
        path = R.where(_handle(held))
        above = os.path.dirname(path)
        if above == path:
            return hold(held, False, False, read)
        up = hold(above, False, False, read)
        try:
            with step(up, os.path.basename(path), False, 0, False, False) as again:
                if os.path.samestat(again.stat(), held.stat()):
                    return up
        except FileNotFoundError:
            pass
        except BaseException:
            up.close()
            raise
        up.close()      # it was renamed in between
    raise R.said(errno.ENOENT, '..')


def step(held, name, create, mode, folder, read):
    if name == '..':
        return _up(held, read)
    access, root = R.LIST if read else 0, _handle(held)

    def once():
        try:
            return R.opened(root, name, access)
        except OSError as e:
            if getattr(e, 'going', False) and not create:
                raise R.said(errno.ENOENT, name) from None
            if not create or e.errno != errno.ENOENT:
                raise
        try:
            private = F._acl().descriptor(True) if not mode & 0o077 else None
            return R.opened(root, name, access, R.CREATE, R.ITSELF | R.FOLDER, private)
        except FileExistsError:      # another made it meanwhile
            return R.opened(root, name, access)
    h = _through(_tried(once), lambda: R.opened(root, name, access, R.OPEN, 0), name)
    held = Held(h, name, read)
    return _folder(held) if folder or read else held


# ----- in a held folder -----

def stat_in(held, name):
    with step(held, name, False, 0, False, False) as x:
        return x.stat()


def open_in(held, name, how, private, mode, exact):
    """Of mode only this: what gives others nothing is made for this user alone. exact says no more here."""
    root = _handle(held)

    def opened(access, make, private, flags):
        security = F._acl().descriptor(False) if private else None
        try:
            h = R.opened(root, name, access, HOW[make], R.ITSELF | R.NO_FOLDER, security)
        except OSError as e:
            if getattr(e, 'status', 0) == R.A_FOLDER:      # a junction is one too
                with step(held, name, False, 0, False, False) as x:
                    raise R.said(errno.ELOOP if x.kind == 'link' else errno.EISDIR, name) from None
            raise
        if F._tag(h)[1] & F.NAMES_ANOTHER:
            R.k.CloseHandle(h)
            raise R.said(errno.ELOOP, name)
        h = _through(h, lambda: R.opened(root, name, access, R.OPEN, R.NO_FOLDER), name)
        return F._descriptor(h, flags)
    try:
        return F._plain(name, how, private or not mode & 0o077, opened)
    except PermissionError as e:
        if getattr(e, 'going', False):
            raise R.said(errno.ENOENT, name) from None
        raise


def open_held(target, how):
    """In a box Windows refuses it (PermissionError) once the name of the file was removed."""
    attributes, tag = _tag(_handle(target))
    kind = _kind(_handle(target), attributes, tag)
    if kind in ('link', 'dir'):
        raise R.said(errno.ELOOP if kind == 'link' else errno.EISDIR, _name(target))
    if kind != 'file':
        raise OSError(errno.EINVAL, 'not a plain file', _name(target))
    return F._plain(None, how, False, lambda access, make, private, flags: F._descriptor(_again(target, access), flags))


def names_in(held, limit):
    try:
        if held._read:
            return R.names(_handle(held), limit)
        with hold(held, False, False, True) as r:
            return R.names(_handle(r), limit)
    except PermissionError:
        if R.going(_handle(held)):      # so a box is told of a folder that was removed
            return []
        raise


def remove_in(held, name, folder):
    root = _handle(held)

    def once():
        h = R.opened(root, name, R.DELETE)
        try:
            attributes, tag = F._tag(h)
            is_folder = attributes & stat.FILE_ATTRIBUTE_DIRECTORY and not tag & F.NAMES_ANOTHER
            if bool(is_folder) != folder:
                raise R.said(errno.ENOTDIR if folder else errno.EISDIR, name)
            R.drop(h, name)
        finally:
            R.k.CloseHandle(h)
    _tried(once)


def move_in(a, name_a, b, name_b):
    """Both by their handles; only from one folder to another inside a box by the path the other one has now."""
    root, to = _handle(a), None if os.path.samestat(a.stat(), b.stat()) else _handle(b)

    def once():
        h = R.opened(root, name_a, R.DELETE)
        try:
            attributes, tag = F._tag(h)
            is_folder = attributes & stat.FILE_ATTRIBUTE_DIRECTORY and not tag & F.NAMES_ANOTHER
            try:
                with step(b, name_b, False, 0, False, False) as old:
                    there = old.kind
            except FileNotFoundError:
                there = None
            if there and is_folder and there != 'dir':
                raise R.said(errno.ENOTDIR, name_b)      # Windows would do it when that is a link
            if there == 'dir' and not is_folder:
                raise R.said(errno.EISDIR, name_b)
            R.move(h, to, name_b)
        finally:
            R.k.CloseHandle(h)
    _tried(once)


def link_in(held, name, target):
    """A folder is linked by a junction, made in the held folder. A link to a file goes by path: the one act here that a swap could turn elsewhere."""
    whole = os.path.normpath(os.path.join(real(held), target))
    if not os.path.isdir(whole):
        why = F._no_symlinks()
        if why:
            try:
                stat_in(held, name)
            except FileNotFoundError:
                pass
            else:
                raise R.said(errno.EEXIST, name)
            raise plat.NotHere(plat.LINK_FILE, why)
        os.symlink(target, os.path.join(real(held), name))
        return
    if platpath.elsewhere(whole):
        raise plat.NotHere(plat.LINK_DIR, 'a junction leads to no share of another machine')
    h = R.opened(_handle(held), name, R.SET | R.DELETE, R.CREATE, R.ITSELF | R.FOLDER)
    try:
        try:
            R.make_junction(h, whole)
        except OSError:
            R.drop(h, name)      # the empty folder made for it
            raise
    finally:
        R.k.CloseHandle(h)


# ----- what a held one is, elsewhere -----

def real(target):
    """What was removed is by then in a folder of the system's own, and that path is what this gives."""
    return R.where(_handle(target))


def path_of(held):
    """The path as it is now: who opens it later opens what is there then."""
    return real(held)


def copy_mode(src, dst, times):
    """Of the mode only whether it is read-only, which a folder never is."""
    for x, number in ((src, errno.ELOOP), (dst, errno.EOPNOTSUPP)):
        if _tag(_handle(x))[1] & F.NAMES_ANOTHER:
            raise R.said(number, _name(x))
    F._copy_basic(_handle(src), _handle(dst), times)
