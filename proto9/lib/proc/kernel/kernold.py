# kernold.py: takes back live procs from an earlier kernel run, checks what is still alive, and locks the root.
# A kernel started again starts the procs it lost when it was cut off, but never a second one on the same root ("When the
# kernel stops and starts again" in aos-spec/proc/kernel/impl): used by kernlib.Kernel.launch. Anything alive under a root
# ("rename" in aos-spec/proc/kernel/rename: kernel rename leaves such a root as it is; aos-boot, aos-shutdown list what is
# left): used by kernrename.py. The lock every kernel holds on its own root while it runs, K/kernel/pid with its pid in it
# ("One kernel per endpoint" in aos-spec/proc/kernel/impl): read by aos-boot and aos-shutdown.
import os
import subprocess
import time

import aos_box
import aos_boxof
import aos_kill
import aos_sock
import platchan
import platfile
import platpath
import platproc
import platview


def boot_id():
    """Read the current boot id, or return None if it cannot be read."""
    return platview.boot_id()


def pid_on(pid, proc, env_name, start=None):
    """pid is alive (not a zombie), matches start time if given, and its env has env_name=proc."""
    if not pid:
        return False
    try:
        seen = platview.row(int(pid))
        if seen.zombie or (start is not None and seen.start != start):
            return False
        return f'{env_name}={proc}'.encode() in platview.env_text(int(pid)).split(b'\0')
    except (OSError, ValueError, IndexError):
        return False


class Adopted:
    """The Popen-like handle for a proc of an earlier run; its actual exit code is unknown."""

    adopted = True
    returncode = None

    def __init__(self, ident):
        self.pid, self.ident = ident[0], ident
        self._ended = False      # wait saw the end: nothing is looked at or signalled after it

    @classmethod
    def take(cls, pid, start, proc, env_name):
        """Check the recorded identity, then that it has not ended. Return a handle or None."""
        try:
            keep = pid_on(pid, proc, env_name, start) and not platproc.wait_end((pid, start), 0)
        except (OSError, AttributeError, OverflowError):
            return None
        return cls((pid, start)) if keep else None

    def poll(self):
        """Return None while alive or 0 once ended; 0 is not the exit code. None too when that cannot be told now (an OSError
        of wait_end, as with no free descriptor): a live proc is never taken for ended."""
        try:
            if self._ended or platproc.wait_end(self.ident, 0):
                return 0
        except OSError:
            pass
        return None

    def wait(self, timeout=None):
        """Wait for the proc to end; return 0 or raise TimeoutExpired."""
        if not self._ended:
            if not platproc.wait_end(self.ident, timeout):
                raise subprocess.TimeoutExpired('taken back', timeout)
            self._ended = True
        return 0

    def ask_stop(self):
        """Ask that one process to stop (its identity is checked), an OS error ignored -> as aos_kill.tell_stop; True, and
        nothing signalled, once its end was seen."""
        return self._ended or aos_kill.tell_stop(self.ident)


def sock_answers(path, timeout=1.0):
    """May something be listening on the sock path? False only for "no such file", "connection refused" (a .sock
    left by a dead proc refuses), a pointer file whose port another program has, and, in a shut-in instance, anything that is
    no socket: a pointer file there is never dialled, the agent in it chose its port (aos_box.sock_fd). Any other error or a timeout is True:
    busy (a full listen queue), or we cannot tell."""
    try:
        aos_sock.connect(path, wait=timeout).close()      # a path over 107 bytes too, and a pointer file
    except platchan.NoAnswer:      # before NotOk: it is one, but somebody is there
        return True
    except (FileNotFoundError, ConnectionRefusedError, platchan.NotOk):      # NotOk: another program has the port
        return False
    except OSError:
        return True
    return True


def still_there(proc, pid, env_name, start=None):
    """-> None when nothing of an earlier run is alive on the root proc; else a short English description of what is:
    the pid kept in the registry (alive, matching start time if given, its env says this root), or proc/.sock that may have a listener (sock_answers)."""
    if pid_on(pid, proc, env_name, start):
        return f'pid {pid} is alive with {env_name}={proc}'
    sp = os.path.join(proc, '.sock')
    if os.path.exists(sp) and sock_answers(sp):
        return f'{sp} may have a listener'
    return None


ROOT_ENVS = (b'AOS_PROC_SELF', b'AOS_KERNEL')     # what a kernel gives what it starts; an agent its tools, llm, screen
AGENT_ENV, TIMER_ENV = b'AOS_AGENT_SELF', b'AOS_TIMER'
# AOS_AGENT_SELF alone does not count: a person's own shell exports it (their node, for `me`) and is not run by the
# tree. What the tree runs with AOS_AGENT_SELF has AOS_KERNEL beside it (an agent's tools, llm and screen, under a
# kernel: the kernel over the agent, which may be above proc), or AOS_TIMER (a timer's target: the timer proc has no
# AOS_KERNEL to give).
NOT_OURS = ('wl-copy', 'xclip', 'xsel')
# Clipboard helpers stay running to serve what was copied: a CLI in a screen starts one when the person copies text
# there, and it keeps that CLI's env. The tree did not ask for it and does not stop it; counted, it would keep
# aos-shutdown failing until the person happens to copy something else.


def alive_under(proc, pid, env_name, start=None):
    """-> None when nothing is alive on the root proc or under it; else a short English description of
    one that is: still_there (the pid kept in the registry, proc/.sock maybe listened on), or any process of ours
    procs_under finds -- a proc that did not end cleanly, one a kernel at proc started (still alive after that kernel
    was cut off), their tools, an eca's CLI in a screen left behind; a program shut in elsewhere that only says it is
    there is not. Only /proc entries we may read are looked at; zombies do not count."""
    old = still_there(proc, pid, env_name, start)
    if old:
        return old
    found = procs_under(proc, (os.getpid(),), first=True)
    return f'pid {found[0][0]} is alive with {found[0][1]}' if found else None


def procs_under(proc, skip=(), first=False, lower=True):
    """-> [(pid, "NAME=value")], sorted by pid: the processes of ours (not zombies, not in skip) the tree runs at proc
    or below it: their env, as they were started, has AOS_PROC_SELF or AOS_KERNEL there, or AOS_AGENT_SELF there with
    AOS_KERNEL (any) or AOS_TIMER beside it. AOS_AGENT_SELF alone is a person's shell (see ROOT_ENVS), not counted;
    nor is a clipboard helper (NOT_OURS).
    A process shut in may write any env for what it starts: for one in a box (aos_boxof) the box says whose it is. What its env
    says counts only where it agrees (at, below or above the instance of that box); without it the box alone counts, said
    as "the box of <instance>"; in a box nobody can be named for, nothing counts. One in no box is taken at its word: it
    could signal and write everything here anyway. So a tree somebody in a box started on a root of its own, outside its
    instance, is seen from inside that box, not from outside it.
    alive_under's look; aos-boot and aos-shutdown list them, skipping themselves and the processes above them. first:
    stop at the first one found (those in no box before those in one). lower False: without those on the roots under
    proc/kernel/procs/: when proc is a kernel they are its procs, and it takes them back itself when it starts again."""
    at, below = proc.encode(), proc.encode() + b'/'
    lower_env = b'AOS_PROC_SELF=' + below + b'kernel/procs/'
    found, boxed, boxes = [], [], aos_boxof.Boxes()
    try:
        names = platview.pids()
    except OSError:
        return found
    for n in sorted(names):
        if n in skip:
            continue
        try:
            if platview.row(n).zombie or os.fsdecode(platview.name_of(n)) in NOT_OURS:
                continue
            env = platview.env_text(n).split(b'\0')
        except (OSError, ValueError, IndexError):
            continue
        box = boxes.look(n)
        if box is not None:      # looked at below: another process may be the one that tells whose box it is
            boxed.append((n, env, box))
            continue
        if not lower and any(kv.startswith(lower_env) for kv in env):
            continue
        kv = root_named(env, at, below)
        if kv:
            found.append((n, kv))
        if first and found:
            return found
    real = os.path.realpath(proc)
    for n, env, box in boxed:
        homes = boxes.homes.get(box)
        if homes is None:
            continue
        env = [kv for kv in env if _agrees(kv, at, below, homes)] if homes else env      # no homes: not a kernel's box
        if not lower and (any(kv.startswith(lower_env) for kv in env) or
                          homes and all(h.startswith(real + '/kernel/procs/') for h in homes)):
            continue
        kv = root_named(env, at, below)
        if not kv and len(homes) == 1 and aos_box.under(min(homes), real):
            kv = f'the box of {min(homes)}'
        if kv:
            found.append((n, kv))
        if first and found:
            break
    return sorted(found)


def root_named(env, at, below):
    """The "NAME=value" of env that puts a process at the root at or below it (procs_under), or None."""
    hit, agent, marked = None, None, False
    for kv in env:
        k, eq, v = kv.partition(b'=')
        if not eq:
            continue
        if k in (TIMER_ENV, b'AOS_KERNEL'):
            marked = True
        if (k in ROOT_ENVS or k == AGENT_ENV) and (v == at or v.startswith(below)):
            if k == AGENT_ENV:
                agent = agent or kv
            else:
                hit = hit or kv
    kv = (agent if marked else None) or hit      # the agent it is for says more than the kernel over it
    return kv.decode('utf-8', 'replace') if kv else None


def _agrees(kv, at, below, homes):
    """May the env entry kv of a process in the box of homes be believed? Only a root at at or below it is asked about: it
    must lie at, below or above the instance of the box, and be written straight (a ".." part leads elsewhere)."""
    k, _, v = kv.partition(b'=')
    if not (k in ROOT_ENVS or k == AGENT_ENV) or not (v == at or v.startswith(below)):
        return True
    if '..' in platpath.parts(os.fsdecode(v)):
        return False
    r = os.path.realpath(os.fsdecode(v))
    return any(aos_box.under(r, h) or aos_box.under(h, r) for h in homes)


def ancestors(pid=None):
    """-> the pids from pid (default: this process) up to 1, pid itself included (aos-boot, aos-shutdown: a shell in the
    tree they are run from is not something left behind)."""
    out, p = [], pid or os.getpid()
    while p is not None and p > 0 and p not in out:
        out.append(p)
        p = platview.parent(p)
    return out


# ----- K/kernel/pid: the lock a kernel holds on its root ("One kernel per endpoint" in aos-spec/proc/kernel/impl) -----
PIDFILE = 'pid'      # K/kernel/pid ("Where the list and state are stored" in aos-spec/proc/kernel: under X/kernel/)
BUSY = 3             # `kernel` exits 3, saying BUSY_SAYS, when another kernel holds the lock (aos-boot reads both)
BUSY_SAYS = 'is served by another kernel already'
TAKE_WAIT = 2.0      # held: tried again for 2 s first (aos-shutdown holds it a moment when it looks, then lets go)


class RootTaken(Exception):
    """Another process holds K/kernel/pid: a kernel runs on K already. .pid: the pid written there (None: none read)."""

    def __init__(self, root, pid):
        self.root, self.pid = root, pid
        super().__init__(f'{root} {BUSY_SAYS} (pid {pid if pid else "unknown"} holds '
                         f'{os.path.join(root, "kernel", PIDFILE)}): not started a second time')


def read_pid(f):
    """The pid written in the open K/kernel/pid, or None (empty, not a number)."""
    try:
        f.seek(0)
        t = f.read(32).decode('ascii', 'replace').strip()
        return int(t) if t.isdigit() and int(t) > 0 else None
    except (OSError, ValueError):
        return None


def open_pidfile(kdir, create):
    """K/kernel/pid, never through a link (O_NOFOLLOW), a plain file. -> the file (platfile.open_plain); FileNotFoundError
    when not there and not create; OSError when it is a link, a folder, a FIFO ..."""
    return platfile.open_plain(os.path.join(kdir, PIDFILE), 'rw' if create else 'r', mode=0o644)


_kept = []      # the files take_root locked: a file object nobody holds is closed, and its lock goes with it


def take_root(kdir, wait=TAKE_WAIT):
    """Lock K/kernel/pid (flock, exclusive) on a file kept open for as long as the kernel runs, then write our pid in it.
    Its fd is close-on-exec and never handed to a proc (kernlib.launch's pass_fds are the namespace's only), so no proc
    keeps the lock after the kernel ends; the file is never removed (drop_root only empties it). Held by another: tried
    again for wait s, then RootTaken. -> the file. OSError: K/kernel/pid cannot be opened (a link, a folder ...)."""
    f = open_pidfile(kdir, True)
    try:
        end = time.monotonic() + wait
        while platfile.lock(f, wait=False) is None:      # the Lock is not kept: the lock lasts as long as f is open
            if time.monotonic() >= end:
                raise RootTaken(os.path.dirname(kdir), read_pid(f))
            time.sleep(0.05)
        f.truncate(0)
        f.seek(0)
        f.write(f'{os.getpid()}\n'.encode())
        _kept.append(f)
        return f
    except BaseException:
        f.close()
        raise


def drop_root(f):
    """The kernel ends: K/kernel/pid emptied (not removed); the lock goes with the process."""
    try:
        f.truncate(0)
    except OSError:
        pass


def holder(kdir):
    """Is K/kernel/pid locked (a kernel runs on K)? Only looks: a shared lock taken and let go at once when no one holds
    it (a kernel starting right then tries again, take_root). -> (held, the pid written there or None). Not there, or
    not a plain file: (False, None)."""
    try:
        f = open_pidfile(kdir, False)
    except OSError:
        return False, None
    with f:
        pid = read_pid(f)
        got = platfile.lock(f, shared=True, wait=False)
        if got is None:
            return True, read_pid(f) or pid
        got.release()
        return False, pid


def left_text(found, n=10):
    """Format at most n live process identities, followed by the count of any omitted ones."""
    text = ', '.join(f'pid {pid} ({env})' for pid, env in found[:n])
    return text + (f', and {len(found) - n} more' if len(found) > n else '')
