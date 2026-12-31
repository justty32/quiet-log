"""aos_blueprint_limits: limits= and caps= of proc(): its limit tables (limits.json) and an eca kernel's memory caps (caps.json), checked, written before it runs, compared, read back.

limits.json: aos-spec/impl/std/limit.

limits={'eca-kernel': [row, ...]}: the key is the D of 'X D limit' (a level, as in ext_add), the rows are the whole of
<x>/<D>/limits.json. A proc that has one is registered stopped, given its files, and only then started, so it never runs
without its limits. A file already there is never changed. The rows of a manager in MANAGERS are checked by its own check,
the one its running kernel uses; what only the running kernel knows is asked of it after the start ('X D limit ls').

caps={'each': {'mem': '8G'}, ...}: the whole of <x>/eca-kernel/caps.json (lib/agent/eca/kernel/ecakcap), of a proc that is an
eca kernel; checked, written, compared and read back the same way.
"""
import importlib
import json
import os
import re
import sys

from aos_blueprint import LEVEL_RE, ROOT_LEVEL, _fail
from aos_blueprint_changed import aos, read_ext, read_meta
from aos_blueprint_diff import ext_of, folder_of

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base'))
import aos_json  # noqa: E402
from aos_limit import NAME, write_atomic  # noqa: E402
import aos_path  # noqa: E402,F401  (puts the folders of lib/ on sys.path)
import ecakcap  # noqa: E402
from ecakbase import DOMAIN  # noqa: E402

CAPS_ARG = 'caps'      # the argument of proc(); the file is DOMAIN/ecakcap.FILE

# D -> (the module with its row_why, the program of the install that is such a kernel by itself or None: only carried by an agent)
MANAGERS = {'eca-kernel': ('ecaklimit', 'lib/agent/eca/kernel/eca-kernel'), 'llm': ('llmklimit', 'lib/llm/kernel/llm-kernel'),
            'attention': ('attention_limit', None)}
ROW_RE = re.compile(r'[0-9]+\t(.*)')      # a line of 'X D limit ls'


def _row_why(level, row):
    """-> '' or why the row is wrong, by the manager's own check; only its being an object for a D not in MANAGERS."""
    if not isinstance(row, dict):
        return f'must be a dict, got {row!r}'
    if level not in MANAGERS:
        return ''
    return importlib.import_module(MANAGERS[level][0]).row_why(row)


def check(call, limits):
    """limits as given to proc() -> a copy {D: [row, ...]}; a wrong key or row fails the call."""
    if not isinstance(limits, dict):
        _fail(call, f"limits must be a dict level -> list of limits, e.g. {{'eca-kernel': [{{'cost': 'running', ...}}]}}, got {limits!r}")
    out = {}
    for level, rows in limits.items():
        if not isinstance(level, str) or not LEVEL_RE.match(level):
            _fail(call, f"limits: {level!r} is not a domain name such as 'eca-kernel' or 'llm'")
        if not isinstance(rows, (list, tuple)):
            _fail(call, f'limits[{level!r}] must be a list of limits (dicts), got {rows!r}')
        try:
            out[level] = json.loads(json.dumps(list(rows), allow_nan=False))      # as it will be read from the file
        except (TypeError, ValueError) as e:
            _fail(call, f'limits[{level!r}] cannot be written as JSON: {e}')
        for i, row in enumerate(out[level], 1):
            why = _row_why(level, row)
            if why:
                _fail(call, f'limits[{level!r}]: limit {i}: {why}')
    return out


def check_caps(call, caps):
    """caps as given to proc() -> a copy; a wrong one fails the call."""
    try:
        doc = json.loads(json.dumps(caps, allow_nan=False))      # as it will be read from the file
    except (TypeError, ValueError) as e:
        _fail(call, f'{CAPS_ARG} cannot be written as JSON: {e}')
    if why := ecakcap.why(doc):
        _fail(call, f'{CAPS_ARG}: {why}')
    return doc


def missing(p, x, home):
    """-> why (English) for each D the proc p, to be at x, will not have or that takes no limit, each row naming a model
    it lacks, and caps when it will not be an eca kernel."""
    folder, out = folder_of(p, home), []
    if not os.path.exists(folder):
        return []               # said already: the target is not there
    if p.caps and (why := _no_limit_at(p, folder, DOMAIN, home)):
        out.append(f'{CAPS_ARG}: {why}')
    for level, rows in p.limits.items():
        why = _no_limit_at(p, folder, level, home)
        if why:
            out.append(f'limits at {level!r}: {why}')
        elif level == 'llm' and not os.path.lexists(os.path.join(x, 'llm', 'conf.json')):     # a proc there may have a list of its own
            names = _models(folder)
            out += [f"limits at 'llm': limit {i}: model {row['model']!r} is not in {folder}/llm/conf.json"
                    for i, row in enumerate(rows, 1) if names is not None and 'model' in row and row['model'] not in names]
    return out


def _models(folder):
    """-> the names in the source's own model list; None when it has none that can be read (its kernel tells then)."""
    try:
        with open(os.path.join(folder, 'llm', 'conf.json'), encoding='utf-8') as f:
            return [m.get('name') for m in aos_json.load(f)['models'] if isinstance(m, dict)]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _no_limit_at(p, folder, level, home):
    """-> why p, started from folder, will not answer 'X <level> limit'; '' when it will, or when only running it tells: a
    program or an extension that is not the install's."""
    from aos_mt import exec_target
    got = exec_target(folder, {**os.environ, 'AOS_HOME': home})
    program = got[0] if got else ''
    if any(alone and _runs(program, os.path.join(home, alone)) for d, (_, alone) in MANAGERS.items() if d == level):
        return ''
    up, _, name = level.rpartition('/')
    if name not in ext_of(p, up or ROOT_LEVEL, home):
        ours = os.path.isdir(os.path.join(folder, 'agent')) or _of_install(program, home)
        return f'{folder} does not carry {level}' if ours else ''
    if level not in MANAGERS and any(os.path.isdir(os.path.join(home, 'lib', top, level)) for top in ('', 'proc', 'agent')):
        return f"{level} takes no limit (these do: {', '.join(MANAGERS)})"
    return ''


def _runs(program, wanted):
    """-> whether the file program is wanted, a link to it, or the stub that runs it."""
    from aos_mt import _is_stub_of
    return bool(program) and (os.path.realpath(program) == os.path.realpath(wanted) or _is_stub_of(program, wanted))


def _of_install(program, home):
    """-> whether the file program is one of the install at home, or a stub that runs one."""
    if os.path.realpath(program).startswith(os.path.realpath(os.path.join(home, 'lib')) + os.sep):
        return True
    try:
        with open(program, 'rb') as f:
            return f.read(200).startswith(b'#!/bin/sh\n# Runs $AOS_HOME/lib/')       # aos_mt.stub_text
    except OSError:
        return False


def path_of(x, level):
    return os.path.join(x, *level.split('/'), NAME)


def caps_path(x):
    return os.path.join(x, DOMAIN, ecakcap.FILE)


def _write(path, value):
    return f'write {path} <<< {json.dumps(value, ensure_ascii=False)}'


def has_files(p):
    """-> whether p has files to write before it runs: it is registered stopped then."""
    return bool(p.limits or p.caps)


def write_lines(p, x):
    """-> the lines of the files of p as show prints them."""
    return [_write(path_of(x, level), rows) for level, rows in p.limits.items()] + ([_write(caps_path(x), p.caps)] if p.caps else [])


def fill(p, x, say):
    """Write each table of p, and its caps, that x has no file of, and say so; a file that says something else is reported,
    never changed. -> the levels whose table was written now. Raises OSError."""
    wrote = []
    for level, rows in p.limits.items():
        text = '[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n]\n' if rows else '[]\n'
        if _put(x, level, path_of(x, level), rows, text, 'limits', say):
            wrote.append(level)
    if p.caps:
        text = '{\n' + ',\n'.join(f'{json.dumps(w, ensure_ascii=False)}: {json.dumps(e, ensure_ascii=False)}' for w, e in p.caps.items()) + '\n}\n'
        _put(x, DOMAIN, caps_path(x), p.caps, text, CAPS_ARG, say)
    return wrote


def _put(x, level, path, value, text, what, say):
    """One file of the level of x, to hold value: written as text when it is not there. -> whether it was written."""
    up, _, name = level.rpartition('/')
    there, why = _load(path)
    if name in ((read_meta(x, up or ROOT_LEVEL) or {}).get('ext-deleted') or []):
        say(f'differs {x}: {level} was taken away (ext-deleted); its {what} are not written')
    elif why:
        say(f'differs {path}: {why}; the blueprint says {json.dumps(value, ensure_ascii=False)}')
    elif there is None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_atomic(path, text)
        say(f'done {_write(path, value)}')
        return True
    elif there[0] == value:
        say(f'there {_write(path, value)}')
    else:
        say(f'differs {path}: it is {json.dumps(there[0], ensure_ascii=False)}, the blueprint says {json.dumps(value, ensure_ascii=False)}')
    return False


def _load(path):
    """-> ([what the file holds], ''), (None, '') when it is not there, (None, why) when it cannot be read as JSON."""
    try:
        with open(path, encoding='utf-8') as f:
            return [aos_json.load(f)], ''
    except FileNotFoundError:
        return None, ''
    except (OSError, ValueError, RecursionError) as e:
        return None, f'cannot read it as JSON ({e})'


def not_in_force(p, x, home, levels):
    """Ask the running x for the tables just written -> '' or why one is not in force: not answered, broken, or other rows."""
    for level in levels:
        rc, out = aos(home, ['req', x, *level.split('/'), 'limit', 'ls'])
        lines = out.splitlines()
        try:
            rows = [json.loads(m[1]) for m in map(ROW_RE.fullmatch, lines) if m]
        except ValueError:
            rows = None
        if rc != 0 or rows != p.limits[level] or any(one.startswith('(broken') for one in lines):
            return f'{path_of(x, level)} is written, but {x} {level} limit ls does not show it in force (exit {rc}): {out}'
    return ''


def read_back(x):
    """-> (limits= for the proc at x, its caps= ({} for none), comments on files the two do not hold, why for those that cannot be read)."""
    limits, caps, notes, bad = {}, {}, [], []
    ext = read_ext(x, ROOT_LEVEL)
    levels = MANAGERS if ext is None else [n for n in ext if isinstance(n, str) and LEVEL_RE.match(n)]     # None: never started
    for level in levels:
        path = path_of(x, level)
        there, why = _load(path)
        if there and not isinstance(there[0], list):
            why = 'not a JSON array'
        elif there:
            why = next((f'limit {i}: {w}' for i, w in enumerate((_row_why(level, r) for r in there[0]), 1) if w), '')
        if why:
            notes.append(f'{path} is not written here: {why}')
            bad.append(f'{path}: {why}')
        elif there:
            limits[level] = there[0]
    if DOMAIN in levels:
        path = caps_path(x)
        there, why = _load(path)
        if there:
            why = ecakcap.why(there[0])
        if why:
            notes.append(f'{path} is not written here: {why}')
            bad.append(f'{path}: {why}')
        elif there:
            caps = there[0]
    if os.path.lexists(path_of(x, 'agent/mail')):
        notes.append(f"{path_of(x, 'agent/mail')} (sizes of its mailbox): a blueprint does not write it")
    return limits, caps, notes, bad
