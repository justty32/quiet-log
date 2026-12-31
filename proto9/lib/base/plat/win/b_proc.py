# b_proc.py: the family "proc" on Windows: the "#!" line and the stubs (the posix texts) are read here, without a sh; processes by jobs (started.py).
import functools
import os
import time
import weakref

import plat

NO_SH = 'Windows has no sh'
SHELLS = ('sh', 'bash', 'dash', 'zsh', 'ksh')
HOME = '$AOS_HOME/'
STUB_MAX = 1 << 14      # a longer file is no stub
DEPTH = 8               # stubs that lead to stubs
SUSPENDED, NO_WINDOW, APART = 0x4, 0x08000000, 0x01000000      # flags of a start; APART: out of the job of who starts it
GONE = 2.0              # s for what was ended to be gone
LOOK = 0.2              # s a wait lasts at most in one piece: a longer one would not hear Ctrl-C


def caps():
    """sh: not counted on where a bash is on the PATH either: on many machines that one is the way into WSL, out of every job and box."""
    return {plat.SH: NO_SH, plat.ASK_STOP: ''}


# ----- the program of a file -----

def argv_of(file, args=()):
    return _argv(os.fspath(file), list(args), DEPTH)


def _argv(file, args, depth):
    if not os.path.dirname(file) and not os.path.splitdrive(file)[0]:
        return [_named(file, file, os.environ), *args]
    with open(file, 'rb') as f:
        head = f.read(STUB_MAX + 1)
    if not head.startswith(b'#!'):
        if not _by_name(file):
            raise OSError(8, 'not a program: no "#!" line, and no ending Windows can start', file)
        if file.lower().endswith(('.bat', '.cmd')):
            _for_cmd(file, args)
        return [file, *args]
    stub = stub_target(head.decode('utf-8', 'replace').replace('\r\n', '\n')) if len(head) <= STUB_MAX else None
    if stub:
        return _stub(file, *stub, args, depth)
    words = head.split(b'\n', 1)[0][2:].decode('utf-8', 'replace').split()
    name = _last(words.pop(0)) if words else ''
    if name == 'env':
        words = words[1:] if words[:1] == ['-S'] else words
        name = words.pop(0) if words else ''
    return [_named(name, file, os.environ), *words, file, *args]


def _last(path):
    return path.replace('\\', '/').rsplit('/', 1)[-1]


def _named(name, file, env):
    """The program a bare name stands for: python is this one; else a folder of the PATH has it, never the cwd."""
    base = name.lower().removesuffix('.exe')
    if base in SHELLS:
        raise plat.NotHere(plat.SH, NO_SH if name == file else '%s; %s is a script for it' % (NO_SH, file))
    if name != file and base.rstrip('0123456789.') == 'python':
        import sys
        return sys.executable
    import shutil      # here: a stub is run by way of this file, and most need only python
    path = next((v for n, v in env.items() if n.upper() == 'PATH'), '')
    for folder in path.split(';') if name else ():
        folder = folder.strip('"')
        found = os.path.isabs(folder) and shutil.which(os.path.join(folder, name))
        if found:
            return found
    raise FileNotFoundError(2, 'no such program' if name == file else 'the program its first line names is not here: %s' % (name or 'none'), file)


def _for_cmd(file, args):
    import re
    for a in args:
        if re.search(r'["%!^&|<>\r\n]', a):
            raise OSError(22, 'cmd would read this word of its command line in another way: %r' % a, file)


def _by_name(path):
    return os.path.splitext(path)[1].upper() in ('.COM', '.EXE', '.BAT', '.CMD')


def _stub(file, target, kind, args, depth):
    """A stub that only leads on is followed here; one that says more to the program is run by stubrun.py."""
    if not depth:
        raise OSError(40, 'too many stubs that lead to stubs', file)
    if kind == 'folder' or kind == 'tool' and args[:1] == ['tooldef']:
        import sys
        said = '' if kind == 'folder' else os.path.normpath(at_home(target, file) + '/tooldef.json')
        if said and not any(c in said for c in '"%!^&') and os.path.isfile(said):      # an agent asks each tool before each model call: 20 ms, not 100
            return [os.path.join(os.environ.get('SYSTEMROOT', r'C:\Windows'), 'System32', 'cmd.exe'), '/d', '/c', 'type', said]
        return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stubrun.py'), file, *args]
    return _argv(at_home(target, file) + ('/.exec' if kind == 'tool' else ''), args, depth - 1)


def at_home(target, file):
    if not target.startswith(HOME):
        return target
    home = os.environ.get('AOS_HOME')
    if not home:
        raise OSError(2, 'AOS_HOME is not set: set it to the aos install and run again', file)
    return os.path.join(home, target[len(HOME):])


def runnable(path):
    """No for a folder."""
    try:
        if not os.path.isfile(path):
            return False
        with open(path, 'rb') as f:
            return f.read(2) == b'#!' or _by_name(os.fspath(path))
    except (OSError, ValueError):
        return False


# ----- one line -----

def one_line(argv, strict=False):
    """As PowerShell reads it. cmd and sh read it the same as long as no word holds one of "$%`!^, a curly quote, a line's end or two
    backslashes together, or ends in a backslash; strict refuses such a word."""
    words = [_word(w) for w in argv]
    if strict:
        for w, said in zip(argv, words):
            if said[0] == "'" or '\\\\' in w:
                raise ValueError('cmd, PowerShell and sh would not all read this word the same: %r' % (w,))
    return ' '.join(words)


def _word(w):
    import re
    if re.fullmatch(r'[\w+=:./-]+', w):
        return w
    if re.search(r'["$%`!^\r\n\u201c-\u201e]|\\$', w):
        return "'%s'" % re.sub("(['\u2018-\u201b])", r'\1\1', w)      # PowerShell takes the curly ones for quotes too
    return '"%s"' % w


# ----- stubs -----

def _texts():
    """The posix half: a source folder made on either system holds the same texts."""
    return plat.part('posix', 'b_proc')


def stub_text(target, kind='folder'):
    return _texts().stub_text(target, kind)


def stub_target(text):
    return _texts().stub_target(text)


# ----- processes: starting -----

def _sys():
    return plat.part('win', 'sys32')


def _jobs():
    return plat.part('win', 'started')


def _env(env):
    """The environment with what any program needs here, and python in UTF-8 unless it says otherwise."""
    env = {n: v for n, v in (os.environ if env is None else env).items() if n.upper() != _jobs().VAR}
    have = {n.upper() for n in env}
    if 'SYSTEMROOT' not in have:
        env['SYSTEMROOT'] = os.environ.get('SYSTEMROOT', r'C:\Windows')      # without it no program has sockets
    if 'PYTHONUTF8' not in have:
        env['PYTHONUTF8'] = '1'
    return env


def _stream(what, n):
    """n: 0, 1 or 2. Ours is named by its number: left out, the program would get those of the hidden console it is given."""
    import subprocess
    if what == 'same':
        try:
            os.fstat(n)
            return n
        except OSError:
            return subprocess.DEVNULL
    if isinstance(what, str):
        return {'pipe': subprocess.PIPE, **({'stdout': subprocess.STDOUT} if n == 2 else {})}[what]
    return subprocess.DEVNULL if what is None else what


def _run(launch, started, flags, **kw):
    """The program, stopped before its first instruction, holding what goes with it."""
    import subprocess
    if launch.keep:
        raise plat.NotHere('proc', 'a program on Windows cannot be given descriptors by number')
    if launch.extra and launch.extra.get('before'):
        raise plat.NotHere('proc', 'nothing can run in a program on Windows before it starts')
    argv, env, program = [os.fspath(a) for a in launch.argv], _env(launch.env), launch.program
    if program is not None:
        program = os.path.join(kw.get('cwd') or os.curdir, program)
        if not os.path.isfile(program):
            raise FileNotFoundError(2, 'no such program', launch.program)
    elif not os.path.dirname(argv[0]):
        program = _named(argv[0], argv[0], env)
    started.keep_env(env)
    for h in started.handles():
        os.set_handle_inheritable(h, True)
    return _popen()(argv, executable=program, env={**env, _jobs().VAR: started.var()}, creationflags=SUSPENDED | NO_WINDOW | flags,
                            startupinfo=subprocess.STARTUPINFO(lpAttributeList={'handle_list': started.handles()}), **kw)


_here = weakref.WeakSet()      # what start gave here and is not apart, for _leave


@functools.cache
def _popen():
    import subprocess

    class Popen(subprocess.Popen):
        """returncode: -9 for what end ended (Windows gives the number without a sign), so it reads as on posix."""

        @property
        def returncode(self):
            return self.__dict__.get('returncode')

        @returncode.setter
        def returncode(self, code):
            self.__dict__['returncode'] = -9 if code == _jobs().KILLED else code
    return Popen


def start(launch, cwd, stdin, stdout, stderr, apart=False):
    """In a job of its own, before its first instruction runs: nothing it starts is outside. The job does not end with who made it."""
    s, started = _sys(), _jobs().make()
    kw = dict(cwd=cwd, stdin=_stream(stdin, 0), stdout=_stream(stdout, 1), stderr=_stream(stderr, 2))
    try:
        try:
            p = _run(launch, started, APART if apart else 0, **kw)
        except PermissionError:
            if not apart:
                raise
            p = _run(launch, started, 0, **kw)      # the job of who starts it lets nobody out: it ends with that one
        try:
            s.need(s.k.AssignProcessToJobObject(started.job, int(p._handle)))
            started.about.first[:] = started.about.now[:] = (p.pid, s.started(int(p._handle)))
        except OSError:
            p.kill()
            p.wait()
            raise
    except BaseException:
        started.close()
        raise
    p.aos_started = started      # let go when p is dropped
    if not apart:
        _here.add(p)
    s.nt.NtResumeProcess(int(p._handle))
    return p


def become(launch):
    """Who asks for the first one's pid is told of the new one (Record.now)."""
    import signal
    s, mine = _sys(), _jobs().mine()
    p = _run(launch, mine, 0, stdin=_stream('same', 0), stdout=_stream('same', 1), stderr=_stream('same', 2))
    try:
        signal.signal(signal.SIGINT, signal.SIG_IGN)      # Ctrl-C is the program's now
    except ValueError:      # not the main thread
        pass
    _stop['fn'], mine.about.hears = None, 0      # what this one would do at a stop goes with it
    mine.about.now[:] = (p.pid, s.started(int(p._handle)))
    s.nt.NtResumeProcess(int(p._handle))
    os._exit(p.wait())


# ----- processes: who it is, and its end -----

def ident(pid):
    """The start time: milliseconds since 1601, so it is another one after every start of the machine too."""
    i = _sys().ident(pid)
    return i and (i[0], str(i[1]))


def _own(ident):
    """(pid, start) with the number sys32 and started work with; a text that is none was not made here, so it fits no process."""
    pid, at = ident
    return pid, int(at) if isinstance(at, str) and at.isascii() and at.isdigit() and len(at) < 19 else -1


def alive(ident):
    return ident is not None and _sys().ident(ident[0]) == _own(ident)


def wait_end(ident, seconds):
    s, (pid, at) = _sys(), _own(ident)
    opened = s.Opened(pid, s.SYNC | s.LOOK)
    with opened as h:
        if opened.none:
            return True
        if not h:
            raise PermissionError(13, 'process %d cannot be waited on' % pid)
        if s.started(h) != at:
            return True
        until = None if seconds is None else time.monotonic() + seconds
        while True:
            left = LOOK if until is None else max(0, min(LOOK, until - time.monotonic()))
            said = s.k.WaitForSingleObject(h, int(left * 1000 + 0.999))
            if said == 0:
                return True
            if said != s.WAITS:      # the wait itself failed: whether it ended is not known
                raise s.error()
            if until is not None and time.monotonic() >= until:
                return False


def exited(p):
    return p.returncode is not None or _sys().ended(int(p._handle))


class _Held:
    """with _Held(p): p is not reaped by another thread meanwhile, when it has aos_lock."""

    def __init__(self, p):
        self.lock = getattr(p, 'aos_lock', None)

    def __enter__(self):
        if self.lock is not None:
            self.lock.acquire()
        return self.lock is not None

    def __exit__(self, *_):
        if self.lock is not None:
            self.lock.release()


def reap(p):
    with _Held(p):
        p.wait()
    return p.returncode


def end(p, tree=True):
    if isinstance(p, (tuple, list)):
        if not tree:
            raise ValueError('an ident has no group to end: tree=False wants what start gave')
        return _end_idents([p] if isinstance(p, tuple) else p)
    with _Held(p) as locked:
        if p.returncode is not None and (tree or locked):
            return 0
        if hasattr(p, 'aos_started'):
            n = _end_job(p.aos_started, {p.pid})
        else:
            n = _end_idents([ident(p.pid)]) if p.returncode is None else 0      # a reaped number may be another's
    return n if tree else 0


def _end_idents(idents):
    n, roots = 0, {x[0] for x in idents if x}
    for x in idents:
        if not alive(x):
            continue
        started = _jobs().of(_own(x))
        if started:
            try:
                n += _end_job(started, roots)
            finally:
                started.close()
        if alive(x):      # nothing of ours goes with it, or it made its own (mine) and is in no job of ours
            n += _end_below(x[0], roots)
    return n


def _end_job(started, roots):
    """-> how many it ended besides roots; the console Windows gives a program is not counted."""
    s, pids = _sys(), started.pids()
    names = s.everyone()
    n = sum(1 for pid in pids if pid not in roots and names.get(pid, (0, ''))[1].lower() != 'conhost.exe')
    held = [h for h in (s.k.OpenProcess(s.SYNC, False, pid) for pid in pids) if h]
    s.k.TerminateJobObject(started.job, _jobs().KILLED)
    until = time.monotonic() + GONE
    for h in held:      # a process leaves the list of the job a moment before it counts as ended
        s.k.WaitForSingleObject(h, max(0, int((until - time.monotonic()) * 1000)))
        s.k.CloseHandle(h)
    while started.pids() and time.monotonic() < until:
        time.sleep(0.005)
    return n


def _end_below(top, roots):
    """What was not started here has no job of ours: it and all found below it are halted, looked at again until none is new, then ended."""
    s, held = _sys(), {}
    try:
        for _ in range(5):
            new = [x for x in s.below(top) if x not in held]
            if not new:
                break
            for x in new:
                h = s.k.OpenProcess(s.END | s.SYNC | s.LOOK | s.HALT, False, x[0])
                if h and s.started(h) == x[1]:
                    s.nt.NtSuspendProcess(h)
                    held[x] = h
                elif h:
                    s.k.CloseHandle(h)
                else:
                    held[x] = None      # it ended meanwhile, or is not ours to end
    finally:
        n = sum(1 for x, h in held.items() if h and s.k.TerminateProcess(h, _jobs().KILLED) and x[0] not in roots)
        for h in filter(None, held.values()):
            s.k.WaitForSingleObject(h, int(GONE * 1000))
            s.k.CloseHandle(h)
    return n


# ----- asking to stop -----

_stop = {}      # fn: what on_stop was given last; busy: held while it runs
_todo = []      # what fn is still to be told


def ask_stop(p):
    """The group of p: what runs with the word of its start in its environment. What was started below it with start has a word of its own and is not told."""
    if isinstance(p, (tuple, list)):
        return _ask_one(p)
    jobs, started, i = _jobs(), getattr(p, 'aos_started', None), None
    if started is None:
        i = ident(p.pid)
        if i is None:
            raise ProcessLookupError(3, 'no such process: %d' % p.pid)
        started = jobs.of(_own(i))
    try:
        pids = started.pids() if started else []
        if i and not pids:
            return _ask_one(i)      # not started by the layer: nobody knows what belongs to it
        if not pids:
            raise ProcessLookupError(3, 'nothing is left of what was started: %d' % p.pid)
        told, one = {}, _sys().ident
        for x in filter(None, map(one, [pid for pid in pids if jobs.word_of(pid) == started.word])):
            got = jobs.of(x)
            if got:
                told[got.word] = told.get(got.word) or _tell(got)
                got.close()
        return any(told.values())
    finally:
        if i and started:
            started.close()


def _ask_one(ident):
    s, (pid, at) = _sys(), _own(ident)
    opened = s.Opened(pid, s.SYNC | s.LOOK)
    with opened as h:      # held: the number stays its own meanwhile
        if not h and not opened.none:
            raise PermissionError(13, 'process %d cannot be looked at' % pid)
        if not h or s.ended(h) or s.started(h) != at:
            raise ProcessLookupError(3, 'no such process: %d' % pid)
        got = _jobs().of((pid, at))
        if not got:
            return False
        try:
            return _tell(got)
        finally:
            got.close()


def _tell(started):
    return bool(started.about.hears and _sys().need(_sys().k.SetEvent(started.event)))


def on_stop(fn, interrupt=True):
    """fn('stop') in a thread of its own, fn('interrupt') in the main thread as python does it; one that comes while fn runs is called after it,
    by whoever runs it then. SystemExit from fn('stop') ends the process (_leave)."""
    import signal
    import threading
    if interrupt:
        signal.signal(signal.SIGINT, lambda *_: _told('interrupt'))
    first, _stop['fn'] = not _stop, fn
    _stop.setdefault('busy', threading.Lock())
    if first:
        mine = _jobs().mine()
        threading.Thread(target=_listen, args=(mine,), name='on_stop', daemon=True).start()
        mine.about.hears = 1


def _told(why):
    """Never two at once, in one thread (a second Ctrl-C) or in two: a lock that fn takes would wait for itself."""
    _todo.append(why)
    while _todo and _stop['busy'].acquire(False):      # not free: who runs fn now takes this one too
        try:
            while _todo:
                why, fn = _todo.pop(0), _stop['fn']
                try:
                    if fn:
                        fn(why)
                except SystemExit as e:
                    if why != 'stop':
                        raise
                    _leave(e.code)
        finally:
            _stop['busy'].release()


def _listen(mine):
    s = _sys()
    while True:
        s.k.WaitForSingleObject(mine.event, 0xFFFFFFFF)
        if _stop['fn'] is None:      # become: it is for the program that is there now
            return
        s.k.ResetEvent(mine.event)      # first: a stop that comes while fn runs is another one
        try:
            _told('stop')
        except BaseException:      # noqa: BLE001 -- lost, as the face says, but not without a word
            import traceback
            traceback.print_exc()


def _leave(code):
    """The main thread may sit in a wait nobody can break. So this ends what it started (its way out would have done it) and the process.
    A child that has ended wakes the main thread, which could then leave first with a code of its own: from the first end to the last the
    interpreter is not let go (PyDLL)."""
    import ctypes
    import sys
    if code is not None and not isinstance(code, int):
        print(code, file=sys.stderr)
        code = 1
    for f in (sys.stdout, sys.stderr):
        try:
            f.flush()
        except (OSError, ValueError, AttributeError):
            pass
    held, s = ctypes.PyDLL('kernel32'), _sys()
    held.TerminateJobObject.argtypes, held.TerminateJobObject.restype = s.k.TerminateJobObject.argtypes, s.k.TerminateJobObject.restype
    held.TerminateProcess.argtypes, held.TerminateProcess.restype = s.k.TerminateProcess.argtypes, s.k.TerminateProcess.restype
    jobs, killed, code = [p.aos_started.job for p in list(_here) if p.returncode is None], _jobs().KILLED, (code or 0) & 0xFFFFFFFF
    sys.setswitchinterval(60)
    for job in jobs:
        held.TerminateJobObject(job, killed)
    held.TerminateProcess(s.HANDLE_SELF, code)


class _Limit:
    def __init__(self, seconds, fn):
        import threading
        self._t = threading.Timer(seconds, fn)
        self._t.daemon = True
        self._t.start()

    def stop(self):
        self._t.cancel()


def time_limit(seconds, fn):
    return _Limit(seconds, fn)


def signal_name(n):
    """The numbers of posix: Windows has none of its own, and python's table there knows no SIGKILL."""
    return {1: 'SIGHUP', 2: 'SIGINT', 3: 'SIGQUIT', 6: 'SIGABRT', 9: 'SIGKILL', 11: 'SIGSEGV', 13: 'SIGPIPE', 14: 'SIGALRM', 15: 'SIGTERM'}.get(n, '')
