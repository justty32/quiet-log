# platproc.py: programs as files (argv, one line, stubs) and as processes (start, become, end, identify, ask to stop); the face of the family "proc", imports only plat.
import plat


def argv_of(file, args=()):
    """The argv that runs the program file with args: a new list, its program first. A file name without a separator is looked
    up as the start itself does. On posix it is exactly [file, *args] and the file is not looked at. A backend may raise
    plat.NotHere (capability sh) for a script that needs sh where there is none, and OSError when it must read the file and
    cannot."""
    return plat.backend('proc').argv_of(file, args)


def runnable(path):
    """path can be run as a program -> bool. On posix exactly os.access(path, os.X_OK): a folder that may be entered passes,
    so a caller that must not take one tests that itself. Where files have no execute bit: a file that starts with "#!" or that
    the system can start by its name."""
    return plat.backend('proc').runnable(path)


def one_line(argv, strict=False):
    """argv written as one string that another program will split into the same words again (a screen's command, a CLI's hook
    setting). On posix exactly shlex.join. On Windows as PowerShell reads it. strict=True, for a line that a program reads and
    not a person: ValueError when some reader of that system would split it in another way (never on posix)."""
    return plat.backend('proc').one_line(argv, strict)


def stub_text(target, kind='folder'):
    """The text of the small program that stands for target of the aos install. kind: 'folder' the .exec of a running folder
    (it tells the program its folder by AOS_OBJ and AOS_OP); 'program' stands where a program was linked into a source
    folder; 'tool' stands for a tool folder ($AOS_HOME/<rest>: tooldef.json and .exec) and answers the word tooldef by
    printing that file. target: a path, or "$AOS_HOME/<rest>"; for 'program' and 'tool' only the latter (it is not quoted),
    else ValueError. ValueError also for another kind."""
    return plat.backend('proc').stub_text(target, kind)


def stub_target(text):
    """A text stub_text made -> (target, kind) that makes it again; None for any other text. Never reads a file."""
    return plat.backend('proc').stub_target(text)


class Launch:
    """What to start: argv (a list; argv[0] is looked up on the PATH of env unless program is given), env (the whole environment;
    None: this process's own), keep (descriptors the child keeps; plat.NotHere where a child cannot be given descriptors by
    number), extra (for backends only), program (the file started as it stands, never looked up). A backend may add to the
    environment what its system needs to start any program."""

    __slots__ = ('argv', 'env', 'keep', 'extra', 'program')

    def __init__(self, argv, env=None, keep=(), extra=None, program=None):
        self.argv, self.env, self.keep, self.extra, self.program = argv, env, keep, extra, program


def start(launch, cwd, stdin, stdout, stderr, apart=False):
    """Start launch in cwd (None: ours) in a session of its own -> the subprocess.Popen, whose tree end finds. stdin, stdout,
    stderr: None (the null device), 'same' (ours), 'pipe' or a file; stderr also 'stdout'. apart=True: the program outlives its
    starter and holds nothing of it (on Windows what is started inside a job cannot leave it: it outlives its starter but ends
    when the proc above it is ended); on posix it changes nothing. posix: extra['before'] runs in the child before the program.
    Keeps no lock on p. Raises what starting raises: OSError, ValueError, subprocess.SubprocessError. A backend may add to the
    environment what its system needs to start any program."""
    return plat.backend('proc').start(launch, cwd, stdin, stdout, stderr, apart)


def become(launch):
    """This process becomes the program of launch: it never returns. OSError when it cannot; nothing is flushed, no signal
    handling is changed. A backend may add to the environment what its system needs to start any program. Where a process cannot
    be replaced the first one stays, waits and passes the exit code on; the pid that was started is then not the program's."""
    plat.backend('proc').become(launch)


def end(p, tree=True):
    """Kill and be done. p: what start gave (or anything with pid and returncode), an ident, or a list of idents (all stopped
    before any is killed). tree=True: it and all that can still be found below it; one already handed to init is not found (on
    Windows the job holds all of them). tree=False: the process group that p leads, also when the leader has ended and was
    reaped; where the system has no process groups, the tree. A reaped p is left alone: with tree=True always, with tree=False
    only when it has the lock aos_lock (a p without it: the caller knows the number is still its group's). An ident with
    tree=False is a ValueError. -> how many were found below (0 for tree=False). Returns without reaping; may be called twice."""
    return plat.backend('proc').end(p, tree)


def ident(pid):
    """(pid, start time) of the live process pid, or None (gone, a zombie). The start time is text that is only compared for
    equality and kept as it is; what it holds is the backend's own matter."""
    return plat.backend('proc').ident(pid)


def alive(ident):
    """ident = (pid, start time), also as a list, is still that process, alive (a zombie is not) -> bool."""
    return plat.backend('proc').alive(ident)


def exited(p):
    """p (what start gave) has ended -> bool; it is not reaped, so its pid and process group stay its own until reap."""
    return plat.backend('proc').exited(p)


def reap(p):
    """Wait for p (what start gave) and reap it, under p.aos_lock when it has one -> its exit code (negative: the signal that
    ended it, on posix)."""
    return plat.backend('proc').reap(p)


def wait_end(ident, seconds):
    """Wait until the process of ident = (pid, start time), no child of ours needed, has ended -> True; False when seconds (None:
    no limit, below 0 as 0) are over. A pid that is gone or is another process by now counts as ended. OSError when it cannot
    be told or waited on: True only when the end is known. Does not reap."""
    return plat.backend('proc').wait_end(ident, seconds)


def ask_stop(p):
    """Ask to stop, without waiting. p: an ident (a tuple or list): that one process, only while it is still that process;
    else ProcessLookupError (gone, a zombie, the number is another's now). Anything else (what start gave, or anything with
    pid): the process group it leads; returncode and aos_lock are not looked at, so the caller knows the number is still
    its own. -> True when it asked. A backend may return False when nobody in there listens (never on posix). Raises what
    signalling raises (OSError). May be called twice."""
    return plat.backend('proc').ask_stop(p)


def on_stop(fn, interrupt=True):
    """From now on a stop of this process calls fn('stop'), and an interrupt calls fn('interrupt'); interrupt=False: the
    interrupt is left as it is. fn is called each time, not once, and never while it runs: one that comes then waits for it. On posix (SIGTERM, SIGINT) fn runs in the main thread, as
    a signal handler does, and what it raises comes through there; call on_stop from the main thread. A backend may call fn
    in another thread; a raise is lost there, so a program that must run there only sets a flag or an event in fn. Only
    SystemExit from fn('stop') still ends the process there: at once, with what it started (not with apart=True)."""
    plat.backend('proc').on_stop(fn, interrupt)


def time_limit(seconds, fn):
    """Call fn() when seconds have passed, unless stopped before -> an object whose stop() ends the limit (may be called
    twice, also after fn ran). One limit at a time for a process. On posix (SIGALRM) fn runs in the main thread and may
    raise; call time_limit from the main thread. A backend may call fn in another thread; a raise is lost there, so a
    program that must run there only sets a flag or an event in fn."""
    return plat.backend('proc').time_limit(seconds, fn)


def signal_name(n):
    """The name of signal number n, as 'SIGKILL' (the n of a negative exit code, or of 128 + n); '' when n names none."""
    return plat.backend('proc').signal_name(n)
