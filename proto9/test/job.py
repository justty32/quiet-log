"""job.py: runs one topic file for ./run: reads its report as it grows, holds it to its times, and looks for what it left running."""
import os, shutil, signal, subprocess, tempfile, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))
CASE_S, FILE_S, FIT_S, SUITE_S, GRACE_S = 15, 45, 60, 180, 8
stop, lock, total = threading.Event(), threading.Lock(), {'PASS': 0, 'FAIL': 0, 'SKIP': 0}
skipped = []


def say(kind, where, why=''):
    with lock:
        total[kind] += 1
        if kind == 'SKIP':
            skipped.append(f'{where}: {why}')
        if kind != 'PASS':
            print(f'{kind} {where}: {why}', flush=True)


def left_under(w):
    """pids of what still runs for the work folder w: w is in its env; or in its command line or cwd, and it is in our cgroup."""
    got, mine, key = [], open('/proc/self/cgroup').read(), w.encode() + b'/'
    for d in filter(str.isdigit, os.listdir('/proc')):
        try:
            env, cmd = (open(f'/proc/{d}/{x}', 'rb').read() for x in ('environ', 'cmdline'))
            if key in env or ((key in cmd or key in os.readlink(f'/proc/{d}/cwd').encode() + b'/')
                              and open(f'/proc/{d}/cgroup').read() == mine):
                got.append((int(d), cmd.replace(b'\0', b' ').decode(errors='replace')[:100]))
        except OSError:
            pass
    return got


def cores():
    """How many cores this run may use: the CPUs it may be on, or less when a cgroup above it has a quota (nproc does not see that)."""
    n, d = len(os.sched_getaffinity(0)), open('/proc/self/cgroup').read().split('::')[-1].strip()
    while d not in ('', '/'):
        try:
            quota, period = open(f'/sys/fs/cgroup{d}/cpu.max').read().split()
            n = min(n, int(quota) // int(period))
        except (OSError, ValueError):      # "max": no quota
            pass
        d = os.path.dirname(d)
    return max(n, 1)


def one(f, home, work, end, aim):
    """Run one topic file. It reports by lines appended to <w>/report (see lib.sh); its own output goes to <w>/log."""
    w = os.path.join(work, f[:-3])
    tmp = tempfile.mkdtemp(prefix='aot-', dir='/tmp')      # short: tmux sockets
    os.makedirs(w + '/home')
    rep = w + '/report'
    open(rep, 'w').close()
    env = {k: os.environ[k] for k in ('USER', 'LOGNAME', 'XDG_RUNTIME_DIR', 'DBUS_SESSION_BUS_ADDRESS') if k in os.environ}
    env.update(PATH=home + '/bin:/usr/local/bin:/usr/bin:/bin', AOS_HOME=home, HOME=w + '/home', TMPDIR=tmp, TERM='xterm-256color',
               LANG='C.UTF-8', T_HOME=home, T_WORK=w, T_REPORT=rep, T_CORES=str(cores()))
    t0 = case_t = time.monotonic()
    case, checks, done, why, killed, buf, took = '-', 0, False, '', 0, '', []
    limit = min(end, t0 + (FILE_S if f != 'fit.sh' else FIT_S if cores() >= 8 else 2 * FIT_S))      # fit.sh is about 250 s of CPU
    with open(w + '/log', 'w') as log, open(rep, encoding='utf-8', errors='replace') as r:
        p = subprocess.Popen(['bash', os.path.join(HERE, f)], env=env, cwd=w, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        while True:
            over = p.poll() is not None      # looked at before the last read: nothing it wrote is missed
            buf += r.read()
            *lines, buf = buf.split('\n')
            now = time.monotonic()
            for l in lines:
                kind, _, rest = l.rstrip().partition(' ')
                if kind in ('CASE', 'DONE'):
                    if case != '-' and not checks and not killed:
                        say('FAIL', f'{f}:{case}', 'nothing was checked')
                    took.append((now - case_t, case))
                    case, case_t, checks, done = rest or '-', now, 0, kind == 'DONE'
                elif kind in total and not killed:
                    checks += 1
                    say(kind, f'{f}:{case}', rest)
            if over:
                break
            if not killed:
                why = ('stopped' if stop.is_set() else f'over {CASE_S} s' if case != '-' and now - case_t > CASE_S else
                       'the whole suite is over its time' if now > end else 'the file is over its time' if now > limit else '')
                if why:
                    say('FAIL', f'{f}:{case}', why)
                    killed = now
                    os.killpg(p.pid, signal.SIGTERM)
            elif now - killed > GRACE_S:
                os.killpg(p.pid, signal.SIGKILL)
            time.sleep(0.05)
    if not killed and not (done and p.returncode == 0):
        say('FAIL', f'{f}:{case}', f'ended early, exit {p.returncode} (see {w}/log)')
    until = time.monotonic() + 2
    while (left := left_under(w)) and time.monotonic() < until:
        time.sleep(0.05)
    for pid, cmd in left:
        say('FAIL', f'{f}:left', f'pid {pid} still ran, killed now: {cmd}')
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    shutil.rmtree(tmp, ignore_errors=True)
    s = time.monotonic() - t0
    slow = ': ' + ', '.join(f'{c} {t:.1f}' for t, c in sorted(took, reverse=True) if t > 0.5) if s > aim else ''
    print(f'{f}: {s:.1f} s (aim: {aim}){slow}', flush=True)
