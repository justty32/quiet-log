# b_view.py: the family "view" on a system with /proc: processes, their state, use, arguments and environment.
import errno, os, time

import plat

_S = plat.part('procfs', 'stat')


def caps():
    """The environment of a process of the same user can be read (/proc/<pid>/environ)."""
    return {plat.PROC_ENV: ''}


def pids(mine=False):
    found = [int(n) for n in os.listdir('/proc') if n.isdigit()]
    if not mine:
        return found
    me, own = os.getuid(), []
    for pid in found:
        try:
            if os.lstat(f'/proc/{pid}').st_uid == me:
                own.append(pid)
        except OSError:
            pass
    return own


def _garbled(pid):
    return OSError(errno.EINVAL, 'what /proc says of the process %s cannot be read' % pid)


def row(pid):
    f = _S.words(pid)
    try:
        tck = os.sysconf('SC_CLK_TCK')
        age = time.clock_gettime(time.CLOCK_BOOTTIME) - int(f[19]) / tck      # the clock is read after the stat
        cpu, ended = sum(int(x) for x in f[11:15]), int(f[13]) + int(f[14])
        return int(f[1]), f[19], f[0] == 'Z', age, cpu * 1000000 // tck, ended * 1000000 // tck
    except (ValueError, IndexError):
        raise _garbled(pid)


def memory(pid):
    with open(f'/proc/{pid}/statm', 'rb') as fh:
        m = fh.read().split()
    try:
        return (int(m[1]) - int(m[2])) * os.sysconf('SC_PAGE_SIZE')
    except (ValueError, IndexError):
        raise _garbled(pid)


def children(pid):
    for t in os.listdir(f'/proc/{pid}/task'):
        with open(f'/proc/{pid}/task/{t}/children', 'rb') as fh:
            text = fh.read()
        yield from map(int, text.split())


def can_measure():
    return os.path.exists(f'/proc/{os.getpid()}/task/{os.getpid()}/children')


def tree(pids):
    return _S.below(*pids)


def parent(pid):
    try:
        return int(_S.words(pid)[1])
    except (OSError, ValueError, IndexError):
        return None


def name_of(pid):
    return _S.name(pid)


def argv_text(pid, most=None):
    with open(f'/proc/{pid}/cmdline', 'rb') as fh:
        return fh.read(most)


def env_text(pid, most=None):
    with open(f'/proc/{pid}/environ', 'rb') as fh:
        return fh.read(most)


def there(pid):
    return os.path.exists(f'/proc/{pid}')


def folder_in_use(path):
    import platfile
    try:
        own = pids(True)
    except OSError:
        return True
    below = path + '/'
    for pid in own:
        at = f'/proc/{pid}'
        try:
            links = [at + '/cwd'] + [f'{at}/fd/{n}' for n in os.listdir(at + '/fd')]
        except OSError:      # it ended meanwhile, or is not ours to look at
            continue
        for x in links:
            try:
                if ((platfile.read_link(x) or '') + '/').startswith(below):
                    return True
            except OSError:
                pass
    return False


def boot_id():
    try:
        with open('/proc/sys/kernel/random/boot_id', encoding='ascii') as fh:
            return fh.read().strip()
    except (OSError, UnicodeError):
        return None
