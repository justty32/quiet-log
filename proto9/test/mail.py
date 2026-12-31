# mail.py: the helper of mail.sh: the take-in of spooled letters cut in-process, many letters spooled, a kill -9 in the middle, and what mail ls then holds.
#   unit HOME FOLDER order|cut1|cut2    cut in-process; exit 0 = nothing lost, nothing twice
#   fill HOME X FIRST N SIZE            N letters t<FIRST>.. into the mail door of the stopped agent X
#   kill R NAME SPOOL LEFT              kernel start NAME, kill -9 its pid once SPOOL holds at most LEFT files
#   once LSFILE N                       "mail ls -a -j" has t1..tN exactly once each, and no number twice
import collections, json, os, signal, subprocess, sys, threading, time

sys.dont_write_bytecode = True


class Cut(BaseException):
    """Stands for kill -9: nothing catches it."""


def unit(H, W, what):
    sys.path.insert(0, os.path.join(H, 'lib', 'base'))
    import aos_path  # noqa: F401
    from agentmail import MailMixin
    from maildoor import DoorMixin

    class Agent(MailMixin, DoorMixin):
        def __init__(self, load=False):
            self.proc, self.cv = proc, threading.Condition(threading.RLock())
            self.up, self.stopping, self.saves = threading.Event(), False, 0
            self.up.set()
            self.disk = os.path.join(proc, 'saved.json')
            self.mail_init()
            if load and os.path.exists(self.disk):
                with open(self.disk) as f:
                    self.mail = json.load(f)

        def emit(self, *a):
            pass

        def save(self):
            self.saves += 1
            with self.cv:
                d = json.dumps(self.mail)
            with open(self.disk, 'w') as f:
                f.write(d)

    def saved():
        if not os.path.exists(a.disk):
            return []
        with open(a.disk) as f:
            return sorted(r['letter']['title'] for r in json.load(f)['box'])

    proc = os.path.join(W, what)
    spool = os.path.join(proc, 'agent', 'mail', 'door', 'spool')
    os.makedirs(spool)
    os.makedirs(os.path.join(proc, 'agent', 'mail', 'spool'))
    for i in range(1, 4):
        with open(os.path.join(spool, f'{i:020d}-1.json'), 'w') as f:
            json.dump({'id': i, 'from': '/x/y', 'to': proc, 'title': f't{i}'}, f)
    a, calls, real = Agent(), [], os.unlink

    def unlink(path, *x, dir_fd=None, **k):      # before each delete of a spool file
        if dir_fd is not None and str(path).endswith('.json'):
            calls.append(path)
            if what == 'order' and len(calls) == 1:
                with os.fdopen(os.open(path, os.O_RDONLY, dir_fd=dir_fd)) as f:
                    title = json.load(f)['title']
                assert title in saved(), f'at the first delete the saved file does not hold {title}: it has {saved()}'
            if what == f'cut{len(calls)}':
                raise Cut()
        return real(path, *x, dir_fd=dir_fd, **k)
    os.unlink = unlink
    try:
        a.mail_take_spool()
    except Cut:
        pass
    os.unlink = real
    if what == 'order':
        assert calls, 'no delete of a spool file seen'
        return 0
    assert len(calls) == int(what[3]), f'the take made only {len(calls)} deletes'
    assert a.saves, 'a spool file was to go before any save'
    b = Agent(load=True)
    b.mail_take_spool()
    got = sorted(r['letter']['title'] for r in b.mail['box'])
    assert got == saved() == ['t1', 't2', 't3'], f'after the restart: mailbox {got}, saved {saved()} (want t1 t2 t3, once each)'
    assert not os.listdir(spool), f'files left in the spool: {os.listdir(spool)}'
    return 0


def fill(H, X, first, n, size):
    sys.path.insert(0, os.path.join(H, 'lib', 'agent', 'mail'))
    sys.path.insert(0, os.path.join(H, 'lib', 'base'))
    import aos_path  # noqa: F401
    import mailput
    for i in range(int(first), int(first) + int(n)):
        r = mailput.put_to(X, json.dumps({'id': i, 'from': '/x/y', 'to': X, 'title': f't{i}', 'text': 'x' * int(size)}).encode())
        assert r.rc == 0, r.text
    return 0


def kill(R, name, spool, left):
    p = subprocess.Popen(['aos', 'req', R, 'kernel', 'start', name], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    pid, end, me = None, time.time() + 8, f'AOS_PROC_SELF={R}/kernel/procs/{name}\0'
    while time.time() < end:
        if pid is None:      # the pid the kernel noted, once that process has this root in its env (cheap: the window is short)
            try:
                with open(f'{R}/kernel/registry.json') as f:
                    new = json.load(f)[name]['pid']
                with open(f'/proc/{new}/environ') as f:
                    pid = new if me in f.read() else None
            except (OSError, ValueError, KeyError):
                pass
        if len(os.listdir(spool)) <= int(left):      # no wait in this loop: the window is short
            break
    if pid:
        os.kill(pid, signal.SIGKILL)
    now = len(os.listdir(spool))
    print(f'killed {pid}, spool now {now}')
    p.wait(8)
    while pid and time.time() < end:      # gone (or a zombie) before the next kernel start
        try:
            with open(f'/proc/{pid}/stat') as f:
                if f.read().rsplit(') ', 1)[1][0] == 'Z':
                    break
        except OSError:
            break
        time.sleep(0.02)
    return 0 if pid and 0 < now <= int(left) else 1


def once(path, n):
    with open(path) as f:
        rows = [json.loads(line) for line in f if line.strip()]
    have = collections.Counter(r['title'] for r in rows)
    bad = [f't{i}: {have[f"t{i}"]} times' for i in range(1, int(n) + 1) if have[f't{i}'] != 1]
    numbers = collections.Counter(r['n'] for r in rows)
    bad += [f'number {k} twice' for k, v in numbers.items() if v > 1]
    print(f'{len(bad)} wrong of {len(rows)} rows: ' + '; '.join(bad[:8]))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit({'unit': unit, 'fill': fill, 'kill': kill, 'once': once}[sys.argv[1]](*sys.argv[2:]))
