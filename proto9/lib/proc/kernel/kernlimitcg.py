# kernlimitcg.py: how the limits of a proc (kernlimit.py) are done on Linux -- a systemd user scope around it, changed by systemctl, read in its cgroup.
# aos-spec/proc/kernel/impl-limit. systemd-run makes the scope at the start (nsbwrap.scope_prefix, shared with the "mem" and "cpu" of an ns
# list); its name is kept with the run, so a kernel that takes the proc back can still change it. The cgroup is looked up by that name:
# the process the kernel knows may be ns-run, which stays outside of it.
import glob
import hashlib
import itertools
import os
import shutil
import subprocess
import time

import aos_cgcap
import nsbwrap
import nslist

SYSTEMCTL_WAIT = 5       # seconds systemctl may take, and then its values to be read back
PAGE = os.sysconf('SC_PAGE_SIZE')      # the kernel keeps memory.max in whole pages
_numbers = itertools.count(1)      # of this process, not of a Kernel: an agent may take kernel off and on again


def under():
    """This process runs under a limit of --limit."""
    return aos_cgcap.pool() is not None


def cannot(limits):
    return nsbwrap.limits_cannot(limits, dict.fromkeys(limits, '--limit'))


def name(proc):
    """The name of a new scope for the proc on root proc."""
    return f'{aos_cgcap.POOL}{hashlib.sha1(os.fsencode(os.path.realpath(proc))).hexdigest()[:10]}-{os.getpid()}-{next(_numbers)}.scope'


def scope(proc, limits):
    """A new scope for a start of the proc on root proc -> (its name, the words before the program)."""
    unit = name(proc)
    return unit, nsbwrap.scope_prefix(limits, unit)


def _folder(unit):
    """The cgroup folder of the scope unit, None when it is not there: systemd puts it right in one of the account's slices."""
    at = glob.escape(aos_cgcap.user_service())
    return next(iter(glob.glob(f'{at}/{unit}') or glob.glob(f'{at}/*/{unit}')), None)


def words(folder, name):
    try:
        with open(os.path.join(folder, name)) as fh:
            return fh.read().split()
    except OSError:
        return []


def used(unit, limits):
    folder = _folder(unit) if 'mem' in limits else None
    now = words(folder, 'memory.current') if folder else []
    return {'mem': int(now[0])} if now else {}


def held(folder):
    """Bytes the scope holds that cannot be given back: all but the files kept in memory; those of a tmpfs stay."""
    now, stat = words(folder, 'memory.current'), words(folder, 'memory.stat')
    d = dict(zip(stat[::2], stat[1::2]))
    return int(now[0]) - int(d.get('file', 0)) + int(d.get('shmem', 0)) if now else 0


def size(n):
    """n bytes for a person: 13.1G, 1.5M."""
    for u in ('G', 'M', 'K'):
        if n >= nslist.UNITS[u]:
            return f'{n / nslist.UNITS[u]:.1f}{u}'
    return str(n)


def too_much(proc_id, now, limits):
    """'' when the now bytes proc_id holds fit in limits, else the refusal."""
    if 'mem' in limits and now > nslist.mem_bytes(limits['mem']):
        return f'refused: {proc_id} holds {size(now)} mem that cannot be freed, asked {limits["mem"]}'
    return ''


def _properties(old, new):
    """The words of systemctl set-property from old to new: all of new, and what only old has back to none."""
    a = nsbwrap.limit_properties(new)
    if 'mem' in old and 'mem' not in new:
        a += ['MemoryMax=infinity', 'MemorySwapMax=infinity']
    if 'cpu' in old and 'cpu' not in new:
        a.append('CPUQuota=')
    return a


def _holds(folder, old, new):
    """Do the files of the cgroup say new (and no limit where only old has one)?"""
    if 'mem' in new or 'mem' in old:
        want = str(nslist.mem_bytes(new['mem']) // PAGE * PAGE) if 'mem' in new else 'max'
        if words(folder, 'memory.max') != [want]:
            return False
    if 'cpu' in new or 'cpu' in old:
        now = words(folder, 'cpu.max')
        if 'cpu' not in new or now[:1] == ['max']:
            return 'cpu' not in new and now[:1] in (['max'], [])
        return len(now) == 2 and abs(int(now[0]) / int(now[1]) - new['cpu']) <= 0.01 * new['cpu']
    return True


def put(unit, folder, old, new):
    """-> '' when new holds in the cgroup, else why not."""
    props = _properties(old, new)
    if not props:
        return ''
    ctl = shutil.which('systemctl')
    if not ctl:
        return 'there is no systemctl on the PATH'
    try:
        r = subprocess.run([ctl, '--user', 'set-property', '--runtime', unit, *props], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=SYSTEMCTL_WAIT, env=nsbwrap.runtime_env())
    except (OSError, subprocess.TimeoutExpired) as x:
        return f'systemctl could not be run ({type(x).__name__})'
    if r.returncode:
        said = r.stdout.decode('utf-8', 'replace').strip().splitlines()
        return f'systemctl exited {r.returncode}' + (f': {said[0][:160]}' if said else '')
    end = time.monotonic() + SYSTEMCTL_WAIT
    while not _holds(folder, old, new):
        if time.monotonic() > end:
            return 'the cgroup does not show the new limits'
        time.sleep(0.01)
    return ''


def change(proc_id, unit, old, new, look):
    folder = _folder(unit)
    if not folder:      # gone when it was emptied: what was in it is under a limit around it
        return new and f'the cgroup {unit} of {proc_id} cannot be found' or ''
    why = look and 'mem' in new and too_much(proc_id, held(folder), new)
    if why:
        return why
    why = put(unit, folder, old, new)
    if why and not _holds(folder, new, old) and put(unit, folder, new, old):
        why += '; the old limits could not be set again either'
    return why and f'the limits of {proc_id} cannot be changed: {why}'


def bring(proc_id, proc, pid, boxed, limits, keep):
    import kernlimitlate
    unit = name(proc)
    return kernlimitlate.bring(proc_id, proc, pid, boxed, limits, unit, lambda held: keep(unit, held))
