# kernset.py: `kernel set <id> ...` (the branch set of aos-spec/proc/kernel): change what a stopped or sleeping proc keeps; same id, same instance.
# Only the kernel's record of the proc changes, all or nothing. What it says counts from the next start, which checks it as
# any start does (--end-behavior: from its next end; --limit of a running one: at once; so these may be set on a running one too). The record P/ns/list.json of a
# proc shut in is not touched here: it says how the last run was, and goes
# only when a start without a box has succeeded (kernns.record_unboxed).
import contextlib
import os
import threading

import aos_box
import aos_lib as L
import kernend
import kernenv
import kernexec
import kernlimit
import kernns
import kernreg

USAGE = ("usage: kernel set <id> [--env NAME=VALUE|'']... [--log <name>|''] [--ns <list file>|'']... [--cwd <abs>|''] "
         "[--boot-behavior wake|stay|always] [--end-behavior stay|on-failure|always] [--grace-wait <seconds>|''] "
         "[--limit <name>=[<max>]|'']... [-- <target> [<argument>...]]")
WHAT, NONE = 'kernel set', 'nothing was changed'


def parse(rest):
    """set's words -> (the proc id, the dict of what is given, '') or (None, None, (exit code, why)). "" takes a --log, --cwd,
    --grace-wait away: None in the dict; among several --env, --ns or --limit it takes away all before it. "env", "limit": (whether what the proc
    has goes first, the names given; a limit of None goes); "nsopt": the whole new list."""
    p = L.AP(WHAT, usage=USAGE[len('usage: '):], allow_abbrev=False)
    kernexec.setting_flags(p)
    p.add_argument('id')
    head, words = kernexec.split(p, rest)
    a = p.parse_args(head)
    gone = {}
    for flag, key in (('log', 'log'), ('cwd', 'cwd'), ('grace_wait', 'grace_wait')):
        if getattr(a, flag) == '':
            gone[key] = None
            setattr(a, flag, None)
    afresh = {flag: '' in (getattr(a, flag) or ()) for flag in ('env', 'limit')}
    for flag in ('env', 'ns', 'limit'):
        v = getattr(a, flag)
        if v and '' in v:
            setattr(a, flag, v[len(v) - v[::-1].index(''):])
    d, bad = kernexec.settings(a, words, WHAT, NONE)
    if d is None:
        return None, None, bad
    d.update(gone)
    for key in afresh:
        if key in d:
            d[key] = (afresh[key], d[key])
    if not d:
        p.error(f'nothing to set ({NONE})')
    return a.id, d, ''


def shut_note(i, e, lists):
    """What to say when the lists or the cwd of a proc that ran shut in were changed. lists: the list files its next start will use."""
    return (f'note: {i} last ran shut in. ' + ('From its next start its lists and cwd as they are now decide what it reaches'
                                               if lists else 'Nothing shuts it in from its next start') +
            ': it then runs with all it wrote while shut in (programs, hooks, settings). Until that start succeeds, those '
            'outside still treat it as shut in.\n')


def limits_of(k, i, e, d):
    """The limits of e as d (what set was given, its nsopt too) leaves them -> (them, ''), or (None, why) when they do not go with its lists."""
    afresh, given = d['limit'] if 'limit' in d else (False, {})
    new = {n: v for n, v in {**({} if afresh else e.get('limit') or {}), **given}.items() if v is not None}
    why = ''
    if new and ('nsopt' in d or any(v is not None for v in given.values())):
        why = kernlimit.files_why(kernns.lists_of(k.dir, d.get('nsopt', e.get('nsopt'))), i)
    return (None, why) if why else (new, '')


def c_set(k, rest, out):
    """`set` on kernel k: 0 and at most a warning or a note on stdout; any refusal: not 0, English, nothing changed."""
    i, d, bad = parse(rest)
    if d is None:
        return k.fail(out, bad[1], bad[0])
    if 'target' in d:
        m, why = kernexec.exec_of(d['target'])
        if not m:
            return k.fail(out, f'{WHAT}: ' + kernexec.NOT_RUN.format(t=kernexec.shown(d['target'])) + f'{why}; {NONE}')
    said = kernenv.tilde_warning(d['env'][1], WHAT) if 'env' in d else ''
    asked = {n: v for n, v in d['limit'][1].items() if v is not None} if 'limit' in d else {}
    why = asked and kernlimit.cannot(asked)      # before the lock: it may try a scope
    if why:
        return k.fail(out, f'{WHAT}: {why}; {NONE}')
    with k.lock:
        e = k.procs.get(i)
        turn = e.setdefault('limit_turn', threading.Lock()) if e and 'limit' in d else contextlib.nullcontext()
    with turn:      # two that set limits of one proc go one after the other
        return _set(k, i, d, said, out)


def _may(k, i, d):
    """Look whether d may be set on the proc i now -> (its entry, the limits it has then, ''), or (None, None, why not). Call under k.lock."""
    e = k.procs.get(i)
    if not e:
        return None, None, f'no proc "{i}"'
    if e['kind'] != 'exec':
        return None, None, f'{i} was added, not started by this kernel: it keeps no settings here'
    live = set(d) <= {'end_behavior', 'limit'}      # what may be set on a running one
    if set(d) != {'end_behavior'} and (e['status'] == 'running' and not live or e.get('busy')):
        return None, None, (
            f'{i} is running: stop it first ("kernel kill {i}" or "kernel sleep {i}")' if e['status'] == 'running' and not live else
            f'a call on {i} has not answered yet (exec, start, wake, kill, sleep or rm --mv): try again when it has')
    limits, why = limits_of(k, i, e, d)
    return (None, None, why) if why else (e, limits, '')


def _set(k, i, d, said, out):
    """c_set once its words are known to be good. The limits of a running proc are changed with k.lock let go: the system may take
    seconds to answer, and everything else this kernel is asked would wait too. The entry is busy meanwhile."""
    with k.lock:      # a start takes the same lock: it sees all of this or none
        e, limits, why = _may(k, i, d)
        if why:
            return k.fail(out, f'{WHAT}: {why}; {NONE}')
        if not ('limit' in d and e['status'] == 'running'):
            more, why = _store(k, i, e, d, limits)
            return _answer(k, i, d, said + more, why, out)
        unit, old = e.get('unit'), e.get('limit') or {}
        e['busy'] = e.get('busy', 0) + 1
    try:
        if limits and not unit:
            return _bring(k, i, e, d, limits, said, out)
        why = kernlimit.change(i, unit, old, limits)
        if why:
            return k.fail(out, f'{WHAT}: {why}; {NONE}')
        with k.lock:
            if k.procs.get(i) is not e or e['status'] == 'running' and e.get('unit') != unit:
                return k.fail(out, f'{WHAT}: {i} was deleted or started again in the meantime; {NONE}')
            more, why = _store(k, i, e, d, limits)
        if why:      # the registry could not be written: the old limits hold again
            left = kernlimit.change(i, unit, limits, old, look=False)
            if left:
                return k.fail(out, f'{WHAT}: {why}, and {left}')
        return _answer(k, i, d, said + more, why, out)
    finally:
        k.release(e)


def _bring(k, i, e, d, limits, said, out):
    """The same for a proc that runs without a scope: it and all under it are put in one."""
    p, more = e.get('popen'), ['']

    def keep(unit, held):
        with k.lock:
            if k.procs.get(i) is not e or e['status'] != 'running' or e.get('popen') is not p:
                return f'{i} was deleted, or ended, in the meantime'
            before, why = dict(e), 'a bug'
            e['unit'], e['uncounted'] = unit, held
            try:
                more[0], why = _store(k, i, e, d, limits)
            finally:
                if why:
                    e.clear()
                    e.update(before)
            return why
    why, note = kernlimit.bring(i, e['root'], e.get('pid'), bool(e.get('ns')), limits, keep)
    return _answer(k, i, d, said + more[0] + note, why, out)


def _answer(k, i, d, said, why, out):
    if why:
        return k.fail(out, f'{WHAT}: {why}; {NONE}')
    k.log(f'{i} set: {", ".join(sorted(d))}')
    out.write(said)
    return 0


def _store(k, i, e, d, limits):
    """Put d into the entry e and write the registry -> (a note for the caller, ''), or ('', why) with e as it was. Call under k.lock."""
    d, before = dict(d), dict(e)
    if 'limit' in d:
        d['limit'] = limits
    if 'env' in d:
        afresh, env = d.pop('env')
        d['env'] = {**({} if afresh else e.get('env') or {}), **env}
    for key, v in d.items():
        if key == 'cwd':      # always there; None: its instance
            e[key] = v
        elif v is None or v in ({}, []) or (key, v) in (('boot_behavior', 'wake'), ('end_behavior', 'stay')):
            e.pop(key, None)
        else:
            e[key] = v
    if d.get('end_behavior') == 'stay':
        e.pop('gave_up', None)
        if kernend.pending(e):      # it waits for a start that is no longer wanted
            e['status'] = 'stopped'
            kernreg.stamp(e)
    try:
        k.save()
    except OSError as x:
        e.clear()
        e.update(before)
        return '', f'cannot write the registry ({x})'
    if any(before.get(key) != e.get(key) for key in ('nsopt', 'cwd')) and aos_box.record_shuts(os.path.join(k.pdir, i)):
        return shut_note(i, e, kernns.lists_of(k.dir, e.get('nsopt'))), ''
    return '', ''
