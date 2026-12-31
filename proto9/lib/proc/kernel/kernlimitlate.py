# kernlimitlate.py: a --limit for a proc that runs without one -- it and all under it are moved, as they run, into one new systemd user scope.
# "A run that has no scope yet" in aos-spec/proc/kernel/impl-limit; Linux only, called by kernlimit.bring. All of them go in or all go back to the cgroups
# they came from. systemd takes a scope away once it is empty (that of an eca's CLI, of a pane of tmux): a small process of ours waits in each
# meanwhile, so that there is a way back.
import os
import shutil
import subprocess
import time
import traceback

import aos_boxof
import aos_cgcap
import aos_procstat
import kernlimitcg as cg
import kernold
import kernreg
import nsbwrap
import nslist
import platproc

BUS_WAIT = 5       # seconds systemd may take for one call, and then to be seen to have done it
TRY = 4            # seconds until none may be outside any more
BACK = 2           # seconds the way back may take
CALM, QUIET = 20, 100      # done after so many fast passes in a row with nothing new; with nothing of ours, but some gone before they were read
PASS_EVERY = 0.002
CLI = 'aos-eca-'   # how the name of a CLI's scope begins (eca-run)
FILES = {'mem': 'memory.max', 'cpu': 'cpu.max'}      # name of a limit -> the file of a cgroup it is in
OWN = (b'AOS_AGENT_SELF=', b'AOS_PROC_SELF=')


class Cannot(Exception):
    """It cannot be done (English: why): all go back."""


def bring(proc_id, root, pid, boxed, limits, unit, keep):
    """Put the running proc on root (its process pid; boxed: shut in, so that is ns-run) and all under it under limits, in the new scope unit.
    keep(what they held before) writes it down once the limits hold -> '' or why not. -> ('', a note for the caller), or (why not, '')."""
    late = Late(proc_id, root, pid, boxed)
    held = late.held()
    why = late.others() or cg.too_much(proc_id, held, limits)
    if why:
        return why, ''
    try:
        late.scope(unit)
        late.sweep()
        why = late.others() or cg.put(unit, late.folder, {}, limits) or keep({'mem': held})
    except (Cannot, OSError) as x:
        why = str(x)
    except Exception as x:      # a bug: they go back all the same
        why = _bug(x)
    try:
        return (why + late.back(unit, limits), '') if why else ('', late.note())
    finally:
        late.let_go()


def _bug(x):
    """What nobody thought of goes into the kernel's log whole -> what the caller is told."""
    traceback.print_exc()
    return f'internal error: {x!r}'


def _own(pid):
    """The cgroup of pid below the mount ("/user.slice/..."), None when it is gone."""
    try:
        with open(f'/proc/{pid}/cgroup') as fh:
            return next((line[3:].rstrip('\n') for line in fh if line.startswith('0::')), None)
    except OSError:
        return None


def _is_cli(c):
    return os.path.basename(c).startswith(CLI)


def _inside(c):
    return [int(p) for p in cg.words(aos_cgcap.CGROUP + c, 'cgroup.procs')]


def _put(pid, c):
    with open(aos_cgcap.CGROUP + c + '/cgroup.procs', 'w') as fh:
        fh.write(str(pid))


def _levels(c):
    """c and every cgroup above it."""
    parts = c.strip('/').split('/')
    return ['/' + '/'.join(parts[:n]) for n in range(len(parts), 0, -1)]


def _table():
    """pid -> (its parent, its session) of every process but zombies."""
    t = {}
    for n in os.listdir('/proc'):
        if n.isdigit():
            try:
                f = aos_procstat.stat(n)
            except OSError:
                continue
            if f[0] not in 'ZX':
                t[int(n)] = int(f[1]), int(f[3])
    return t


def _env(pid):
    with open(f'/proc/{pid}/environ', 'rb') as fh:
        return fh.read().split(b'\0')


def _bytes(pid):
    """What pid holds that is no file: its part of what it shares; its own count when that is not to be read."""
    for name, keys in (('smaps_rollup', (b'Pss_Anon:', b'Pss_Shmem:')), ('status', (b'RssAnon:', b'RssShmem:'))):
        try:
            with open(f'/proc/{pid}/{name}', 'rb') as fh:      # status has the name of the process: see aos_procstat
                return sum(int(line.split()[1]) for line in fh if line.startswith(keys)) << 10
        except (OSError, ValueError, IndexError):
            pass
    return 0


def _bus(*w):
    """One call to the account's systemd -> '' or why not."""
    ctl = shutil.which('busctl')
    if not ctl:
        return 'there is no busctl on the PATH'
    try:
        r = subprocess.run([ctl, '--user', 'call', 'org.freedesktop.systemd1', '/org/freedesktop/systemd1', 'org.freedesktop.systemd1.Manager',
                            *map(str, w)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=BUS_WAIT,
                           env=nsbwrap.runtime_env())
    except (OSError, subprocess.TimeoutExpired) as x:
        return f'busctl could not be run ({type(x).__name__})'
    said = r.stdout.decode('utf-8', 'replace').strip().splitlines()
    return '' if not r.returncode else f'systemd refused {w[0]}' + (f': {said[0][:160]}' if said else '')


class Late:
    def __init__(self, proc_id, root, pid, boxed):
        self.id, self.root, self.pid = proc_id, root, pid
        self.pool = self.folder = self.unit = None
        self.asked = False      # systemd said yes to the scope: the proc's own process will be in it, if not at once
        self.was = {}      # pid -> the cgroup it was taken from
        self.wait = {}     # a scope they were taken from -> our process that keeps it there
        self.clis = {}     # a CLI's scope with a limit -> the root of its agent
        self.known = set()      # looked at in the last round: not ours
        # and those around this kernel: a try cut off in the middle left some of them where all of them started
        self.around = {a for c in {*self.main(pid, boxed), _own(os.getpid()) or '/'} for a in _levels(c)}

    # ---- what there is ----
    def main(self, pid, boxed):
        """The cgroups a proc itself runs in: ns-run stays outside of the scope its box is in."""
        pids = [pid] + ([p for p, (up, _) in _table().items() if up == pid] if boxed else [])
        return {c for c in map(_own, pids) if c}

    def cli(self, c):
        """The scope of a CLI under the proc; not one that is around the proc or this kernel (an agent started this tree from its shell)."""
        return _is_cli(c) and c not in self.around

    def caps(self, c):
        """The names of the limits set on the cgroup c or above it, up to those that are around the proc too."""
        near = [aos_cgcap.CGROUP + a for a in _levels(c) if a not in self.around and a != self.pool]
        return [n for n, f in FILES.items() if any(cg.words(a, f)[:1] not in ([], ['max']) for a in near)]

    def name(self, root):
        """An agent or proc under this one for a person: web, build/x."""
        at = root[len(self.root):].replace('/kernel/procs/', '/').strip('/') if root.startswith(self.root + '/') else ''
        return at or (self.id if root == self.root else root)

    def others(self):
        """'' when nothing under it has a limit of its own, else which ones have."""
        got, todo = [], [self.root]
        while todo:
            at = todo.pop()
            try:      # one shut in may have put anything there
                reg = kernreg.read(at + '/kernel') if os.path.isfile(at + '/kernel/registry.json') else {}
            except (kernreg.Unreadable, OSError):
                continue
            for i, e in reg.items():
                if e['kind'] != 'exec' or e['status'] != 'running' or not e.get('pid'):
                    continue
                root = f'{at}/kernel/procs/{i}'
                names = [n for n in FILES if n in (e.get('limit') or {}) or n in {x for c in self.main(e['pid'], e.get('ns')) for x in self.caps(c)}]
                got += [f'{self.name(root)} ({", ".join(names)})'] if names else []
                todo.append(root)
        return got and (f'refused: under {self.id} these have a limit of their own, which one around them all would end: {", ".join(sorted(got))}: '
                        'take those away first') or ''

    def members(self):
        """pid -> its cgroup, of every process that belongs to the proc ("What belongs to it")."""
        t = _table()
        ours = {p for p, _ in kernold.procs_under(self.root)} | {self.pid}
        kids = {}
        for p, (up, _) in t.items():
            kids.setdefault(up, []).append(p)

        def down(todo):
            while todo:
                new = [c for c in kids.get(todo.pop(), ()) if c not in ours]
                ours.update(new)
                todo += new
        down(list(ours))
        lead = {p for p in ours if p in t and t[p][1] == p}
        more = [p for p, (_, s) in t.items() if s in lead and p not in ours]
        ours.update(more)
        down(more)
        for c in {_own(p) for p in ours}:
            if c and self.cli(c):
                ours.update(_inside(c))
        ours -= {w.pid for w in self.wait.values()}
        self.known = set(t) - ours
        return {p: c for p in ours if p in t and (c := _own(p))}

    def outside(self):
        """Those still to be moved: not one in a cgroup with another limit that is not a CLI's (a program put itself there)."""
        return [(p, c) for p, c in self.members().items() if c != self.pool and (self.cli(c) or not self.caps(c))]

    def held(self):
        return sum(_bytes(p) for p, _ in self.outside())

    # ---- in ----
    def scope(self, unit):
        """The new scope, with the proc's own process in it and no limits yet."""
        self.unit, self.was[self.pid] = unit, _own(self.pid)
        if (self.was[self.pid] or '').endswith('.scope'):
            self.stay_in(self.was[self.pid], self.pid)
        why = _bus('StartTransientUnit', 'ssa(sv)a(sa(sv))', unit, 'fail', 4, 'PIDs', 'au', 1, self.pid, 'CollectMode', 's', 'inactive-or-failed',
                   'OOMPolicy', 's', 'continue', 'Delegate', 'b', 'true', 0)
        if why:
            raise Cannot(f'a scope could not be made around it: {why}')
        self.asked = True
        end = time.monotonic() + BUS_WAIT
        while not (_own(self.pid) or '').endswith('/' + unit):
            if time.monotonic() > end or not _own(self.pid):
                raise Cannot('a scope could not be made around it: its process is not in it')
            time.sleep(0.002)
        self.pool = _own(self.pid)
        self.folder = aos_cgcap.CGROUP + self.pool

    def move(self, p, c):
        self.was.setdefault(p, c)
        if c.endswith('.scope') and c not in self.wait:
            self.stay_in(c, p)
        try:
            _put(p, self.pool)
        except (ProcessLookupError, FileNotFoundError):
            if not os.path.isdir(self.folder):
                raise Cannot('its processes ended meanwhile')
        except PermissionError:      # the scope of a login is not the account's: its systemd asks that of the system
            why = _bus('AttachProcessesToUnit', 'ssau', self.unit, '', 1, p)
            if why and _own(p):
                raise Cannot(f'its process {p} could not be moved: {why}')
        except OSError as x:
            raise Cannot(f'its process {p} could not be moved ({x.strerror or x})')

    def stay_in(self, c, p):
        """The first of a scope is to be moved: keep the scope there, and note whose limit goes with it when it is a CLI's."""
        self.wait[c] = w = platproc.start(platproc.Launch(['cat']), None, 'pipe', None, None)      # ends with this kernel too: its stdin does
        try:
            _put(w.pid, c)
        except PermissionError:      # that of a login: there is no way back into it at all
            return
        except OSError as x:
            if _own(p) == c:
                raise Cannot(f'the scope {os.path.basename(c)} could not be kept ({x.strerror or x})')
        if self.cli(c) and self.caps(c):
            try:
                said = [kv[len(n):] for n in OWN for kv in _env(p) if kv.startswith(n)]
            except OSError:
                said = []
            self.clis[c] = os.fsdecode(said[0]) if said else os.path.basename(c)

    def sweep(self):
        """Until none is outside: what is inside starts everything inside. The rounds see all of /proc, but one that lives a few milliseconds
        and starts the next slips through; the passes are quick enough for it, but see only the cgroups they were taken from."""
        end = time.monotonic() + TRY
        while time.monotonic() < end:
            clean = 0
            for _ in range(5):
                clean = 0 if self.round() else clean + 1
                if clean == 2:
                    break
            if self.passes(end) and not self.round():
                return
        raise Cannot(f'new processes of it kept coming outside of the scope for {TRY} s')

    def round(self):
        out = self.outside()
        for p, c in out:
            self.move(p, c)
        return len(out)

    def passes(self, end):
        """-> whether nothing more came."""
        calm = quiet = 0
        boxes = aos_boxof.Boxes()
        while calm < CALM and quiet < QUIET:
            if time.monotonic() > end:
                return False
            found = lost = False
            waiting = {w.pid for w in self.wait.values()}
            for c in set(self.was.values()):
                for p in _inside(c):
                    if p in waiting or p in self.known and not self.cli(c):
                        continue
                    ours = True if self.cli(c) else self.ours(p, boxes)
                    if ours:
                        self.move(p, c)
                        found = True
                    else:
                        self.known.add(p)
                        lost = lost or ours is None
            quiet = 0 if found else quiet + 1
            calm = 0 if found or lost else calm + 1
            if not found:
                time.sleep(PASS_EVERY)
        return True

    def ours(self, p, boxes):
        """Does the new process p belong to it? None: it ended before that could be told."""
        try:
            env = _env(p)
            f = aos_procstat.stat(p)
        except (ProcessLookupError, FileNotFoundError):
            return None
        except OSError:
            return False
        if f[0] in 'ZX':
            return None
        at = os.fsencode(self.root)
        return _own(int(f[1])) == self.pool or boxes.look(p) is None and bool(kernold.root_named(env, at, at + b'/'))

    # ---- back, and the end ----
    def origin(self, p):
        """The cgroup p was taken from; one born in the scope: that of the nearest above it."""
        if p in self.was:
            return self.was[p]
        t, seen = _table(), set()
        while p not in self.was and p in t and p not in seen:
            seen.add(p)
            p = t[p][0]
        return self.was.get(p, self.was[self.pid])

    def back(self, unit, limits):
        """All that are in the scope go where they were -> what to add to the reason."""
        if not self.pool:      # systemd may have done it all the same, but too late
            end = time.monotonic() + (BACK if self.asked else 0)
            while not (at := _own(self.pid) or '').endswith('/' + unit):
                if not at or time.monotonic() > end:
                    return ''
                time.sleep(0.002)
            self.pool, self.folder = at, aos_cgcap.CGROUP + at
        stuck, said, end = set(), False, time.monotonic() + BACK
        while time.monotonic() < end:
            todo = [p for p in _inside(self.pool) if p not in stuck]
            if not todo:
                break
            for p in todo:
                try:
                    _put(p, self.origin(p))
                except ProcessLookupError:
                    pass
                except OSError:
                    stuck.add(p)
                except Exception as x:      # a bug: once more; one born inside goes where the proc itself was
                    said = said or bool(_bug(x))
                    self.was.setdefault(p, self.was[self.pid])
        left = len(_inside(self.pool))
        if not left:
            return ''
        why = cg.put(unit, self.folder, limits, {})
        return f'; {left} of its processes could not go back to their cgroups: they run on in {unit}, ' + (f'maybe with the limit ({why})' if why else 'without limits')

    def let_go(self):
        """Our processes in their old scopes end, and with them the scopes that are empty now."""
        for w in self.wait.values():
            w.stdin.close()
        for w in self.wait.values():
            try:
                w.wait(1)
            except subprocess.TimeoutExpired:
                w.kill()
                w.wait()

    def note(self):
        who = sorted(set(map(self.name, self.clis.values())))
        return who and (f'note: {len(who)} running CLI{"s" * (len(who) > 1)} had a limit of {"their" if len(who) > 1 else "its"} own, which is gone: '
                        f'only the limit of {self.id} holds now: {", ".join(who)}\n') or ''
