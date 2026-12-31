# kernmv.py: `kernel rm --mv <folder> <id>` ("rm --mv" in aos-spec/proc/kernel): the proc leaves the list, its instance is moved to a folder the caller names.
# The move is one rename. Where that cannot be (another file system, a bind mount too) it is a copy (kerncopy.py), made without the
# lock while the entry is held busy; only a copy that is whole gets the folder's name, and only then does the original go.
# The instance of a proc shut in was written from inside: outside X/kernel/procs/ the place no longer tells that, so its
# record gets the mark P/ns/kept first (aos_box.KEPT), and those outside go on running nothing from it.
import errno, os

import aos_box
import aos_lib as L
import kerncopy
import kernfd
import kerngone
import kernold
from kernexec import shown

WHAT, NONE = 'kernel rm --mv', 'nothing was changed'


def _mark(P):
    """P/ns/kept made (an empty file), never through a link. OSError, kernfd.LinkError when it cannot."""
    nfd = kernfd.walk(P, ['ns'])
    try:
        os.close(os.open(aos_box.KEPT, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=nfd))
    finally:
        os.close(nfd)


def _unmark(P):
    try:
        nfd = kernfd.walk(P, ['ns'])
        try:
            os.unlink(aos_box.KEPT, dir_fd=nfd)
        finally:
            os.close(nfd)
    except (kernfd.LinkError, OSError):
        pass      # left behind it changes nothing: in X/kernel/procs/ the place tells already


def _to_why(k, to):
    """'' when an instance can be moved to the path to, else why not."""
    if os.path.lexists(to):
        return f'{shown(to)} is there already'
    up = os.path.dirname(to)
    if not os.path.isdir(up):
        return f'{shown(up)} is not a folder'
    real = os.path.join(os.path.realpath(up), os.path.basename(to))
    if aos_box.INSTANCE.fullmatch(real) or aos_box.under(real, os.path.realpath(k.pdir)):
        return f'{shown(to)} is where a kernel keeps the instances of its procs'
    if aos_box.place(up) is not None:
        return f'{shown(to)} is in an instance shut in a namespace: the agent there could change what is kept'
    return ''


def c_mv(k, i, to, out):
    """rm --mv on kernel k. Success: 0, nothing printed. Any refusal: not 0, one English line, and it is as it was."""
    bad = L.path_check(WHAT, shown(to), 'the folder to keep it at is a unix path')
    if bad:
        return k.fail(out, f'{bad[1]}; {NONE}', bad[0])
    to = os.path.normpath(to)
    no = lambda why, none=f'; {NONE}': k.fail(out, f'{WHAT}: {why}{none}')
    with k.lock:
        e = k.procs.get(i)
        if not e:
            return no(f'no proc "{i}"')
        if e['kind'] != 'exec':
            return no(f'{i} was added, its root is not here: "kernel rm {i}" takes it off the list and leaves it where it is')
        if e['status'] == 'running':
            return no(f'{i} is running: stop it first ("kernel kill {i}")')
        if e.get('busy'):
            return no(f'a call on {i} has not answered yet (exec, start, wake, kill, sleep or rm --mv): try again when it has')
        old = os.path.join(k.pdir, i)
        if os.path.islink(old) or not os.path.isdir(old):
            return no(f'its root {old} is not a folder (a link, or missing)')
        why = _to_why(k, to)
        if why:
            return no(why)
        alive = kernold.alive_under(old, e.get('pid'), 'AOS_PROC_SELF', e.get('pid_start'))
        if alive:
            return no(f'something under {old} is still alive ({alive}): stop that first ("kernel start {i}", then "kernel kill {i}")')
        boxed = aos_box.record_shuts(old)
        if not boxed and aos_box.place(old) is not None:      # its files came from inside a box above it, and no record of its own would tell
            return no(f'{old} is in an instance shut in a namespace: keep that whole instance instead')
        try:
            if boxed:
                _mark(old)
            kerngone.of(k).stage(i, old)      # what it spent: before the instance leaves its place
            os.rename(old, to)
        except (kernfd.LinkError, OSError) as x:
            kerngone.of(k).unstage(i)
            if getattr(x, 'errno', None) != errno.EXDEV:
                if boxed:
                    _unmark(old)
                return no(f'cannot move {old} to {shown(to)} ({x})')
            e['busy'] = e.get('busy', 0) + 1
            e['moving'] = True      # no start and no rm --kill until it is let go (kernlib.launch, kerncalls._rm_instance)
        else:
            return _off_list(k, i, e, old, to, boxed, no, lambda: os.rename(to, old))
    try:
        return _copied(k, i, e, old, to, boxed, no, out)
    finally:
        with k.lock:
            e['busy'] -= 1
            e.pop('moving', None)


def _copied(k, i, e, old, to, boxed, no, out):
    """c_mv where a rename cannot be: copy, look at it, give it its name, take the entry off, delete the original."""
    up = os.path.dirname(to)
    k.log(f'{i}: {shown(to)} is on another file system than its root: copying')
    part, why = kerncopy.copy(old, up, i, boxed, lambda: k.closed)
    if not why:
        with k.lock:
            alive = kernold.alive_under(old, e.get('pid'), 'AOS_PROC_SELF', e.get('pid_start'))
            why = kerncopy.STOPPING if k.closed else f'something under {old} is alive now ({alive})' if alive else _to_why(k, to)
            if not why:
                try:
                    os.rename(part, to)
                except OSError as x:
                    why = str(x)
            if not why:
                def back():
                    left = kerncopy.drop(to)
                    if left:
                        raise OSError(left)
                kerngone.of(k).stage(i, old)      # the original still has its place until it is dropped below
                rc = _off_list(k, i, e, old, to, boxed, no, back)
                left = '' if rc else kerncopy.drop(old)
                return k.fail(out, f'{WHAT}: {i} is off the list and whole at {shown(to)}, but its old root {old} could not be deleted '
                                   f'({left}): delete what is left there yourself') if left else rc
    left = kerncopy.drop(part) if part else ''
    if boxed:
        _unmark(old)
    why = f'cannot copy {old} to {shown(to)}, on another file system ({why})'
    if left:
        return k.fail(out, f'{WHAT}: {why}; {i} is as it was, but part of the copy is left at {shown(part)} ({left}): delete that yourself')
    return no(why)


def _off_list(k, i, e, old, to, boxed, no, back):
    """The instance is at to, what it spent staged: the entry leaves the list (under k.lock). back() undoes what brought it there, for when that cannot be written."""
    k.procs.pop(i)
    try:
        k.save()
    except OSError as x:      # still on the list on disk: put it back, so it is as before
        k.procs[i] = e
        try:
            back()
        except OSError as y:
            kerngone.of(k).unstage(i)
            return no(f'cannot write the registry ({x}), nor take {shown(to)} back ({y}): it is at {shown(to)}, still on the list', '')
        kerngone.of(k).unstage(i)      # after back(): until then the stage stands for the proc
        if boxed:
            _unmark(old)
        return no(f'cannot write the registry ({x})')
    kerngone.of(k).merge(i)
    k.log(f'{i} taken off the list, its root kept at {shown(to)}')
    return 0
