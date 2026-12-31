# ecakcap.py: the memory caps of the CLIs of one eca kernel, K/eca-kernel/caps.json -- reading and checking it, what `get cap` lists, `set cap` sets.
# {"each": {"mem": "8G"}, "all": {"mem": "40G"}, "<agent root>": {"mem": "16G"}}; a max is a size, a number of bytes, or "none".
# "each": the scope of one CLI (ecakmem, an agent's own entry before it); "all": all CLIs of K together (ecaktotal). Spelled like the kernel's --limit.
# "eca-kernel get cap, set cap" in aos-spec/agent/eca/kernel/impl/cap.
import json, os, threading

import aos_json
from aos_args import caller_why
from aos_limit import Broken, write_atomic
from nslist import mem_bytes
from ecakbase import DOMAIN
import platpath
import platproc

GET, SET = 'get', 'set'         # "K eca-kernel get <name>", "K eca-kernel set <name> --...": the eca kernel's variables, read and written
CAP = 'cap'                     # the one variable there is
WHO_FLAG, MEM_FLAG, RESET_FLAG = '--who', '--mem', '--reset'      # of set cap
FILE = 'caps.json'              # in K/eca-kernel/
EACH, ALL = 'each', 'all'       # the two <who> that are no agent's root
MEM = 'mem'                     # the one <name> of an entry in FILE
NONE = 'none'                   # the <max> (and --mem) that says: no cap
DEFAULT_MEM = '8G'              # of EACH without an entry; ALL has none
FROM_DEFAULT, FROM_FILE = 'default', 'file'      # third column of the list
NAMES = {MEM: f'a size above 0: 12G, 500M, 64K, a number of bytes, or {NONE} (no cap)'}


def size(v):
    """A max (positive bytes, or "<number>K|M|G") -> bytes, or None when it is not one."""
    try:
        return mem_bytes(v)
    except OverflowError:
        return None


def who_ok(who):
    return who in (EACH, ALL) or (platpath.is_abs(who) and not caller_why(who))


def command(K, who, mx):
    """The call that sets one cap, as it is said to others: the one place that spells it. K, who and mx are quoted for a shell;
    who or mx None: left as <who>, <size> for the reader to fill in."""
    who = '<who>' if who is None else platproc.one_line([who])
    mx = '<size>' if mx is None else platproc.one_line([mx])
    return f'aos req {platproc.one_line([K])} {DOMAIN} {SET} {CAP} {WHO_FLAG} {who} {MEM_FLAG} {mx}'


def why(doc):
    """'' when the parsed file doc is well formed, else why not (English)."""
    if not isinstance(doc, dict):
        return 'not a JSON object'
    for who, entry in doc.items():
        if not who_ok(who):
            return f'{json.dumps(who)} is not {EACH}, {ALL} or an agent\'s root (an absolute path)'
        if not isinstance(entry, dict):
            return f'{json.dumps(who)}: not a JSON object'
        for name, mx in entry.items():
            if name not in NAMES:
                return f'{json.dumps(who)}: no cap is called {json.dumps(name)}; the names are {", ".join(NAMES)}'
            if mx != NONE and size(mx) is None:
                return f'{json.dumps(who)}: "{name}" takes {NAMES[name]}, not {json.dumps(mx)}'
    return ''


def _own(doc, who):
    """-> (does who have a max of its own in doc, that max)."""
    entry = doc.get(who)
    return (True, entry[MEM]) if isinstance(entry, dict) and MEM in entry else (False, None)


def of(doc, who):
    """who: EACH, ALL, an agent's root, or None (an agent without a name) -> (its max as written, None when there is no cap; FROM_DEFAULT | FROM_FILE)."""
    has, mx = _own(doc, who)
    if not has and who != ALL:
        has, mx = _own(doc, EACH)
    if not has:
        mx = NONE if who == ALL else DEFAULT_MEM
    return None if mx == NONE else mx, FROM_FILE if has else FROM_DEFAULT


def cap(doc, who):
    """-> (bytes or None, the max as written or None); None: no cap."""
    mx = of(doc, who)[0]
    return (None, None) if mx is None else (size(mx), mx)


def _shown(doc, who):
    mx = of(doc, who)[0]
    return f'{MEM}={NONE if mx is None else mx}'


def text(doc):
    """What `get cap` lists: who TAB mem=<max> TAB default|file, one line each: EACH, ALL, then the agents with a cap of their own."""
    whos = [EACH, ALL] + [w for w in doc if w not in (EACH, ALL) and _own(doc, w)[0]]
    return ''.join(f'{w}\t{_shown(doc, w)}\t{of(doc, w)[1]}\n' for w in whos)


def _said(doc, who):
    """A cap as Caps.set() answers it: whose it is when not who's own."""
    more = '' if _own(doc, who)[0] else f', {FROM_DEFAULT}' if who in (EACH, ALL) else f', as {EACH}'
    return _shown(doc, who) + more


class Caps:
    """The caps of K/eca-kernel (folder): read again at every use, so a change by hand counts too."""

    def __init__(self, folder):
        self.path = os.path.join(folder, FILE)
        self.lock = threading.Lock()      # set

    def raw(self):
        """-> the parsed file, not checked ({} with no file); Broken when it cannot be read or is not JSON."""
        try:
            with open(self.path, encoding='utf-8') as fh:
                return aos_json.loads(fh.read())
        except FileNotFoundError:
            return {}
        except OSError as e:
            raise Broken(f'{self.path}: cannot read it ({e.strerror or e})')
        except (ValueError, RecursionError) as e:
            raise Broken(f'{self.path}: not JSON ({e})')

    def read(self):
        """-> the file's object ({} with no file); Broken with the file and the reason."""
        doc = self.raw()
        if bad := why(doc):
            raise Broken(f'{self.path}: {bad}')
        return doc

    def caps(self):
        """-> (the caps in force, ''), or ({}, why) for a bad file: the defaults are in force then."""
        try:
            return self.read(), ''
        except Broken as e:
            return {}, f'{e}; the defaults are in force ({EACH} {MEM}={DEFAULT_MEM}, {ALL} {MEM}={NONE})'

    def set(self, who, mx):
        """set cap --who <who> --mem <mx> (mx None: --reset, who's own max taken out) -> (exit code, text): 0 and one line; 2 for a
        wrong who or size; 1 when the file cannot be read or written, is no object, or would still be wrong. Nothing is changed unless 0."""
        how = RESET_FLAG if mx is None else f'{MEM_FLAG} {mx[:80]}'

        def no(rc, reason):
            return rc, f'{SET} {CAP} {WHO_FLAG} {who[:80]} {how}: {reason}; nothing changed'

        if not who_ok(who):
            return no(2, f'{WHO_FLAG} is {EACH}, {ALL} or an agent\'s root (an absolute path)')
        if mx is not None and mx.isascii() and mx.isdigit():
            try:
                mx = int(mx)
            except ValueError:      # more digits than int takes
                pass
        if mx is not None and mx != NONE and size(mx) is None:
            return no(2, f'{MEM_FLAG} takes {NAMES[MEM]}')
        with self.lock:
            try:
                doc = self.raw()
            except Broken as e:
                return no(1, str(e))
            if not isinstance(doc, dict):
                return no(1, f'{self.path}: not a JSON object')
            was = _said(doc, who)
            entry = dict(doc[who]) if isinstance(doc.get(who), dict) else {}
            if mx is None:
                entry.pop(MEM, None)
            else:
                entry[MEM] = mx
            if entry:
                doc[who] = entry
            else:
                doc.pop(who, None)
            if bad := why(doc):
                return no(1, f'{self.path}: {bad}')
            lines = ',\n'.join(f'{json.dumps(w, ensure_ascii=False)}: {json.dumps(e, ensure_ascii=False)}' for w, e in doc.items())
            try:
                write_atomic(self.path, '{\n' + lines + '\n}\n' if lines else '{}\n')
            except OSError as e:
                return no(1, f'cannot write {self.path} ({e.strerror or e})')
        return 0, f'{CAP}: {who} {_said(doc, who)} (was {was})'
