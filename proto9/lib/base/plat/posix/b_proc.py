# b_proc.py: the family "proc" on a posix system: files run by path and "#!", shlex lines, sh stubs; processes by sessions, groups, pidfds, signals, /proc.
import errno, os, signal

import plat

_S = plat.part('procfs', 'stat')      # the one reader of /proc/<pid>/stat

HOME = '$AOS_HOME/'
SH = '/bin/sh'
_GUARD = ': "${AOS_HOME:?is not set: export AOS_HOME=<the aos install> and run again}"\n'
# kind -> what comes before the target in the text's comment line, and what comes after it
_MARKS = {
    'folder': ('#!/bin/sh\n# Runs ', ' of the aos install for this folder (aos-spec/proc/portable, "Links into the install").\n'),
    'program': ('#!/bin/sh\n# Runs the program $AOS_HOME/', ' of the aos install (aos-spec/proc/portable, "Links into the install").\n'),
    'tool': ('#!/bin/sh\n# Runs the tool folder $AOS_HOME/',
             ' of the aos install (aos-spec/proc/portable, "Links into the install"); `tooldef` prints its tooldef.json.\n'),
}


def caps():
    """sh is here when /bin/sh can be run; ask-stop is here (SIGTERM); terminal is not built yet."""
    return {plat.SH: '' if os.access(SH, os.X_OK) else 'no %s that can be run' % SH, plat.ASK_STOP: ''}


def argv_of(file, args=()):
    return [file, *args]


def runnable(path):
    return os.access(path, os.X_OK)


def one_line(argv, strict=False):
    import shlex
    return shlex.join(argv)


def stub_text(target, kind='folder'):
    if kind not in _MARKS:
        raise ValueError('no kind of stub is named %r' % (kind,))
    head, tail = _MARKS[kind]
    if kind != 'folder':
        if not target.startswith(HOME):
            raise ValueError('a stub of kind %s runs only what is under %s: %r' % (kind, HOME, target))
        rest = target[len(HOME):]
        if kind == 'program':
            return head + rest + tail + _GUARD + 'exec "$AOS_HOME/%s" "$@"\n' % rest
        ask = '[ "$1" = tooldef ] && exec cat "$AOS_HOME/%s/tooldef.json"\n' % rest
        return head + rest + tail + _GUARD + ask + 'exec "$AOS_HOME/%s/.exec" "$@"\n' % rest
    import re
    import shlex
    home = target.startswith(HOME)
    if not home:
        q = shlex.quote(target)
    elif re.fullmatch(r'[A-Za-z0-9._/+@%-]+', target[len(HOME):]):
        q = '"%s"' % target
    else:
        q = '"$AOS_HOME"/' + shlex.quote(target[len(HOME):])
    guard = _GUARD if home else ''
    return head + target + tail + guard + 'd=$(cd "$(dirname "$0")" && pwd) || exit 126\nAOS_OBJ=$d AOS_OP=exec exec %s "$@"\n' % q


def stub_target(text):
    for kind, (head, tail) in _MARKS.items():
        if not text.startswith(head):
            continue
        at = text.find(tail, len(head))
        while at >= 0:      # a target may hold the words of the tail: every place is tried
            target = (HOME if kind != 'folder' else '') + text[len(head):at]
            if stub_text(target, kind) == text:
                return target, kind
            at = text.find(tail, at + 1)
    return None


def start(launch, cwd, stdin, stdout, stderr, apart=False):
    import subprocess
    words = {'same': None, 'pipe': subprocess.PIPE, 'stdout': subprocess.STDOUT}

    def std(x):
        if x is None:
            return subprocess.DEVNULL
        return words[x] if isinstance(x, str) else x
    extra, program = launch.extra, launch.program
    if program is not None and not os.path.dirname(program):
        program = os.path.join(os.curdir, program)      # Popen would look a bare name up on the PATH
    return subprocess.Popen(launch.argv, stdin=std(stdin), stdout=std(stdout), stderr=std(stderr), cwd=cwd, env=launch.env,
                            start_new_session=True, pass_fds=launch.keep, executable=program,
                            preexec_fn=extra.get('before') if extra else None)


def become(launch):
    if launch.env is None:
        if launch.program is not None:
            os.execv(launch.program, launch.argv)
        os.execvp(launch.argv[0], launch.argv)
    if launch.program is not None:
        os.execve(launch.program, launch.argv, launch.env)
    os.execvpe(launch.argv[0], launch.argv, launch.env)


class _Held:
    """with _Held(p) as live: p (a Popen) not reaped by another thread meanwhile -- run_capture reaps its own under
    p.aos_lock (none: a Popen of someone else, nothing held); live = not reaped yet (its pid and process group are still
    its own and may be signalled)."""

    def __init__(self, p):
        self.p, self.lock = p, getattr(p, 'aos_lock', None)

    def __enter__(self):
        if self.lock is not None:
            self.lock.acquire()
        return self.p.returncode is None

    def __exit__(self, *exc):
        if self.lock is not None:
            self.lock.release()


_stat = _S.live      # (parent pid, start time) of the live process pid, or None


def ident(pid):
    st = _stat(pid)
    return (pid, st[1]) if st else None


def alive(x):
    st = _stat(x[0])
    return bool(st) and st[1] == x[1]


below = _S.below


def _signal(x, sig):
    """sig to x = (pid, start time) only while it is still that process: through a pidfd (opened, then checked, then
    signalled: the pid cannot go to another process in between). True = sent."""
    pid, start = x
    try:
        fd = os.pidfd_open(pid)
    except (AttributeError, OSError) as e:
        if isinstance(e, OSError) and e.errno == errno.ESRCH:      # gone
            return False
        if not alive(x):      # no pidfd here: checked just before, the best there is
            return False
        try:
            os.kill(pid, sig)
            return True
        except OSError:
            return False
    try:
        if not alive(x):
            return False
        signal.pidfd_send_signal(fd, sig)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def _signal_all(procs, sig):
    for x in procs:
        _signal(x, sig)


def _stop_kill(procs=(), group=None):
    """SIGKILL to each (pid, start time) of procs, to everything below them and (group: a pid) to that process group
    and everything below its leader. They are stopped first (SIGSTOP), looked at again until none is new, so none starts
    another between the look and the kill; whatever goes wrong on the way, all that was stopped gets SIGKILL (none is
    left stopped). -> how many were found below (procs and the group not counted)."""
    seen = {}
    roots = [x for x in procs if alive(x)]
    try:
        _signal_all(roots, signal.SIGSTOP)
        for _ in range(5):
            if group is not None:
                try:
                    os.killpg(group, signal.SIGSTOP)
                except OSError:
                    pass
            tops = [x[0] for x in roots] + ([group] if group is not None else [])
            new = [x for x in below(*tops) if seen.get(x[0]) != x[1]]
            if not new:
                break
            seen.update(new)
            _signal_all(new, signal.SIGSTOP)
    finally:
        if group is not None:
            try:
                os.killpg(group, signal.SIGKILL)
            except OSError:
                pass
        _signal_all(roots, signal.SIGKILL)
        _signal_all(seen.items(), signal.SIGKILL)
    return len(seen)


def end(p, tree=True):
    if isinstance(p, (tuple, list)):
        if not tree:
            raise ValueError('an ident has no group to end: tree=False wants what start gave')
        return _stop_kill([p] if isinstance(p, tuple) else p)
    with _Held(p) as live:
        if tree:
            return _stop_kill(group=p.pid) if live else 0
        if not live and getattr(p, 'aos_lock', None) is not None:
            return 0      # (another's Popen: as before, the caller knows it is not reaped)
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
    return 0


def exited(p):
    try:
        return os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    except ChildProcessError:
        return True


def reap(p):
    with _Held(p):
        p.wait()
    return p.returncode


def _start_now(pid):
    """[start time] of the process pid, [] when it is known to be gone; any other OSError is raised: it cannot be told."""
    try:
        f = _S.words(pid)
    except (FileNotFoundError, ProcessLookupError):
        return []
    return f[19:20]


def wait_end(ident, seconds):
    import select
    pid, start = ident
    try:
        fd = os.pidfd_open(pid)
    except OSError as e:
        if e.errno == errno.ESRCH or _start_now(pid) != [start]:      # gone, or the number is another's (a thread's)
            return True
        raise
    try:
        if _start_now(pid) != [start]:      # after the open: the pid may have gone to another process
            return True
        p = select.poll()
        p.register(fd, select.POLLIN)
        return bool(p.poll(None if seconds is None else max(0, seconds) * 1000))      # poll rounds up to whole ms
    finally:
        os.close(fd)


def _not_that():
    return ProcessLookupError(errno.ESRCH, os.strerror(errno.ESRCH))


def ask_stop(p):
    import signal
    if not isinstance(p, (tuple, list)):
        os.killpg(p.pid, signal.SIGTERM)
        return True
    pid = p[0]
    try:
        fd = os.pidfd_open(pid)
    except (AttributeError, OSError) as e:
        if isinstance(e, OSError) and e.errno == errno.ESRCH:      # gone
            raise
        if not alive(p):      # no pidfd here: checked just before, the best there is
            raise _not_that()
        os.kill(pid, signal.SIGTERM)
        return True
    try:
        if not alive(p):
            raise _not_that()
        signal.pidfd_send_signal(fd, signal.SIGTERM)
        return True
    finally:
        os.close(fd)


def on_stop(fn, interrupt=True):
    import signal
    todo, busy = [], []

    def got(why):      # a signal that comes while fn runs waits for it: fn is never inside itself (an Event it sets would wait for its own lock)
        todo.append(why)
        while todo and not busy:
            busy.append(1)
            try:
                while todo:
                    fn(todo.pop(0))
            finally:
                busy.clear()
    signal.signal(signal.SIGTERM, lambda *_: got('stop'))
    if interrupt:
        signal.signal(signal.SIGINT, lambda *_: got('interrupt'))


class _Limit:
    def stop(self):
        """The limit is over: fn is not called after this."""
        import signal
        signal.setitimer(signal.ITIMER_REAL, 0)


def time_limit(seconds, fn):
    import signal
    signal.signal(signal.SIGALRM, lambda *_: fn())
    signal.setitimer(signal.ITIMER_REAL, seconds)
    return _Limit()


def signal_name(n):
    import signal
    try:
        return signal.Signals(n).name
    except ValueError:
        return ''
