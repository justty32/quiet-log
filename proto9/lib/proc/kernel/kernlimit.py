# kernlimit.py: the limits of a proc (`exec --limit`, `set --limit`; aos-spec/proc/kernel/limit): the names there are, the words read, what is refused.
# NAMES is the one table of names: a new one is a row here and its part in the file of the system. How a system does it is a file of its own
# (Linux: kernlimitcg.py) with under, cannot, scope, change, bring and used; nothing here, or in what calls this, asks which name a limit has.
import re
import sys

import aos_box
import nslist
from nslist import NsError

NUMBER = re.compile(r'[0-9]{1,30}(\.[0-9]{1,30})?')


def _number(text):
    """text as an int or a float, None when it is neither."""
    m = NUMBER.fullmatch(text)
    return None if not m else float(text) if m.group(1) else int(text)


def _mem(v):
    return nslist.mem_bytes(v) is not None


def _cpu(v):
    return nslist.cpu_ok(v)


# name -> (does this max fit: a number or a string, what fits)
NAMES = {'mem': (_mem, 'a size above 0: 12G, 500M, 64K, or a number of bytes'),
         'cpu': (_cpu, f'CPUs, {nslist.CPU_MIN} or more: 6, 0.5')}


class Refused(NsError):
    """A start that must not be made because of a limit (English: which one, and why)."""
    lead = 'a limit of it cannot be set'


def parse(words, what, none):
    """The words of --limit -> ({name: its max, a number as one, or None when it is empty}, '') or (None, why), exit code 2. The later of
    two of one name counts. what, none: the call, and what a refusal did, for the text."""
    d = {}
    for w in words:
        name, eq, mx = w.partition('=')
        if not eq or name not in NAMES:
            why = 'it takes <name>=<max>' if not eq else f'no limit is called {name[:40]!r}'
            return None, f'{what} --limit {w[:80]}: {why}; the names are {", ".join(NAMES)}; {none}'
        v = None if mx == '' else _number(mx)
        v = mx if v is None and mx else v
        if v is not None and not NAMES[name][0](v):
            return None, f'{what} --limit {w[:80]}: {name} takes {NAMES[name][1]}; the names are {", ".join(NAMES)}; {none}'
        d[name] = v
    return d, ''


def _system():
    """The file that does it on this system, None when there is none."""
    if not sys.platform.startswith('linux'):
        return None
    import kernlimitcg
    return kernlimitcg


def here_why():
    """'' when this kernel can set limits on this system at all, else why not."""
    return '' if _system() else 'this kernel cannot set a limit on this system'


def under_why():
    """'' unless this kernel runs under a limit of --limit itself, its own or that of one above it: then why it sets none below."""
    s = _system()
    return ('this kernel is under a limit, and it cannot set one inside that; it can when it is started again without one'
            if s and s.under() else '')


def cannot(limits):
    """'' when each of limits (name -> max) can be set by this kernel here and now, else which one, and why. May take seconds."""
    bad = next((n for n, v in limits.items() if n not in NAMES or not NAMES[n][0](v)), None)
    if bad is not None:
        return f'"{bad}": this kernel does not know this limit, or not this max'
    why = here_why() or under_why()
    return f'"{", ".join(limits)}": {why}' if why else _system().cannot(limits)


def limiting(lists):
    """The first of lists ((file, its object)...) that limits use: (the file, the keys it does it with), or None."""
    for f, doc in lists:
        keys = [n for n in aos_box.LIMITS if n in doc]
        if keys:
            return f, ', '.join(keys)
    return None


def lists_why(lists, proc_id):
    """'' when --limit goes with these lists ("Not together with a list that limits"), else which file is in the way."""
    got = limiting(lists)
    return f'the ns list {got[0]} of {proc_id} limits {got[1]}: take it out, or drop --limit' if got else ''


def files_why(files, proc_id):
    """lists_why of the list files a next start would read; one that cannot be read is for that start to tell."""
    lists = []
    for f in files:
        try:
            lists.append((f, nslist.read(f)))
        except NsError:
            pass
    return lists_why(lists, proc_id)


def at_start(proc, e, lists):
    """What a start of the proc on root proc (entry e, its lists read) needs for its limits -> (the name of its scope, the words before its
    program), or (None, None) when it has none. Refused when they cannot be set, or a list limits use where that cannot be."""
    limits = e.get('limit')
    if not limits:
        got = limiting(lists)
        why = got and under_why()
        if why:
            raise Refused(f'{got[0]}: "{got[1]}": {why}')
        return None, None
    why = lists_why(lists, proc.rsplit('/', 1)[-1]) or cannot(limits)
    if why:
        raise Refused(why)
    return _system().scope(proc, limits)


def change(proc_id, unit, old, new, look=True):
    """The limits of a running proc go from old to new, now (look: not when more is held than new allows). unit: the scope of this run, None
    when it has none. -> '' when they hold, else why not, and old holds again."""
    if not unit:
        return new and f'{proc_id} runs without a scope' or ''
    s = _system()
    return s.change(proc_id, unit, old, new, look) if s else here_why()


def bring(proc_id, proc, pid, boxed, limits, keep):
    """The proc on root proc runs without a scope (its process pid; boxed: it is shut in): it and all under it come under limits, as they run.
    keep(the name of the scope, name -> what they held before): writes that down when the limits hold -> '' or why not. -> ('', a note for the caller), or
    (why not, '') and all of it goes on as before."""
    s = _system()
    return s.bring(proc_id, proc, pid, boxed, limits, keep) if s else (here_why(), '')


def used(unit, limits):
    """What the running proc of this scope uses now, name -> amount: only of the names of limits, and only those that can be told."""
    s = _system()
    return s.used(unit, limits) if s and unit and limits else {}
