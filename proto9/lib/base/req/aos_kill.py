# aos_kill.py: ending what a caller ran -- killpg (the process group), killtree (the group and everything below it, in
# whatever session), stop_kill and tell_stop for processes known as (pid, start time), so a pid given out again to
# another process is never signalled. aos_caller (run_capture) and agentscreen (an eca's screen) use it. The ending
# itself, the stop and what is below are the bottom layer's (platproc.end, ask_stop; platview.tree).
import platproc
import platview


def killpg(p):
    """SIGKILL to p's process group. A p of run_capture that was reaped already is left alone (its pid may be another's)."""
    platproc.end(p, tree=False)


def proc_id(pid):
    """-> (pid, start time) of the live process pid, or None: what stop_kill and tell_stop take, so that a pid given out again
    to another process later is never signalled."""
    return platproc.ident(pid)


def proc_alive(x):
    """x = (pid, start time) is still that process, alive (not a zombie)."""
    return platproc.alive(x)


def procs_below(*pids):
    """-> [(pid, start time)]: every live process below pids (their children, theirs, ...), whatever process group or
    session they moved to. One that was handed over to init (its parent ended) is no longer below it. No /proc: []."""
    return platview.tree(*pids)


def tell_stop(*who):
    """platproc.ask_stop (SIGTERM) to each of who (idents, or what start gave) in turn, every one tried -> True when any was
    asked. One that cannot be signalled (gone) counts as asked: only a backend's False says that nobody listens."""
    told = False
    for x in who:
        try:
            told = platproc.ask_stop(x) or told
        except OSError:
            told = True
    return told


def stop_kill(procs=()):
    """SIGKILL to each (pid, start time) of procs and to everything below them, all stopped first, so none starts another
    in between (platproc.end). -> how many were found below (procs not counted)."""
    return platproc.end([tuple(x) for x in procs])


def killtree(p):
    """SIGKILL to p's process group and to everything below p: what it started that moved to a session of its own goes
    too (a CLI runs each shell command in a new session; killpg alone leaves those running after their parent is
    gone); platproc.end. A p already reaped is left alone (its pid may be another's now): run_capture reaps its own under
    p.aos_lock, so another thread's killtree (an agent's kill_children) never hits a pid given out again."""
    platproc.end(p)
