# respart.py: the state of a resource kernel -- the kinds declared, who holds and who waits, whose turn it is, now.json; the words are its mixins'.
# aos-spec/proc/res. R/res/kinds.json is kept across a restart; places are not: they are open requests. Everything in self.q and
# self.kinds changes under self.cv, and every change calls changed(), which lets one thread write now.json and the record in R/use/.
import json
import os
import secrets
import threading
import time

import aos_lib as L
import aos_use as U
import aos_userec
import proclib as P
from resbase import BLOCKED, DOMAIN, HELD, KINDS, NOT_NOW, NOW, STOP_WAIT, WAITING
from resline import LineMixin
from restake import TakeMixin

FIELDS = {'max': int, 'unit': str, 'says': str}      # of a kind, each may be null; and "hold", true or false


def load(path):
    """kinds.json -> {name: kind}; one that is not there: none. ValueError when it is not whole: never guessed over."""
    try:
        with open(path, encoding='utf-8') as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict):
        raise ValueError('it is not an object')
    for name, k in doc.items():
        if not (isinstance(k, dict) and set(k) == {*FIELDS, 'hold'} and type(k['hold']) is bool
                and all(k[f] is None or type(k[f]) is t for f, t in FIELDS.items()) and (k['max'] is None or k['max'] >= 0)):
            raise ValueError(f'the entry "{name}" is not a resource')
    json.dumps(doc, ensure_ascii=False).encode()      # half a character cannot be written again: a ValueError too
    return doc


class ResPart(TakeMixin, LineMixin):
    """Life: up(), dom() for every "res ..." call, stop(), wait_done(), close()."""

    def __init__(self, root):
        self.root, self.dir = root, os.path.join(root, DOMAIN)
        os.makedirs(self.dir, exist_ok=True)
        self.kinds = load(os.path.join(self.dir, KINDS))
        self.cv = threading.Condition(threading.RLock())
        self.q, self.n, self.stopping = [], 0, False      # q: entries, in the order of the line
        self.epoch, self.gone = secrets.token_hex(4), {}  # gone: resource -> what those that left had spent
        self.dirty, self.ended = threading.Event(), False

    def log(self, msg):
        L.logline(DOMAIN, msg)

    def fail_text(self, msg):
        return f'res {self.root}: {msg}'

    # ----- whose turn -----
    def of(self, name, state=None):
        """(under cv) The entries of a resource; of those waiting only the ones not leaving already."""
        return [e for e in self.q if e['name'] == name and state in (None, e['state']) and (e['state'] == HELD or e['end'] is None)]

    def used(self, name):
        return sum(e['amount'] for e in self.of(name, HELD))

    def give(self, e):
        e.update(state=HELD, since=time.time(), key=secrets.token_hex(8))

    def dispatch(self):
        """(under cv) Give what is free, in the order of the line. The first of a resource that does not fit keeps those behind it waiting."""
        for name, k in self.kinds.items():
            free = None if k['max'] is None else k['max'] - self.used(name)
            for e in self.of(name, WAITING):
                if self.stopping:
                    e['end'] = NOT_NOW, self.fail_text('stopping')
                elif k['max'] is not None and e['amount'] > k['max']:
                    e['end'] = BLOCKED, self.fail_text(f'{e["amount"]} of "{name}" is more than there is ({k["max"]})')
                elif k['hold'] or free is not None and e['amount'] > free:
                    break
                else:
                    self.give(e)
                    free = None if free is None else free - e['amount']
        self.cv.notify_all()
        self.changed()

    # ----- what others read -----
    def spent(self, name):
        return self.gone.get(name, 0) + sum(e['spent'] or 0 for e in self.of(name, HELD))

    def told(self, name):
        """(under cv) Has anyone said what was spent of it."""
        return name in self.gone or any(e['spent'] is not None for e in self.of(name, HELD))

    def table(self):
        """(under cv) -> the resources as they are now."""
        return [{'name': n, 'used': self.used(n), 'max': k['max'], 'waiting': len(self.of(n, WAITING)), 'unit': k['unit'],
                 'hold': k['hold'], 'says': k['says'], 'spent': self.spent(n) if self.told(n) else None}
                for n, k in sorted(self.kinds.items())]

    def line(self):
        """(under cv) -> who holds and who waits, without the keys."""
        return [{f: e[f] for f in ('n', 'state', 'name', 'amount', 'from', 'since', 'spent', 'note')}
                for state in (HELD, WAITING) for e in self.q if e['state'] == state and (state == HELD or e['end'] is None)]

    def changed(self):
        self.dirty.set()

    def writer(self):
        while True:
            self.dirty.wait()
            self.dirty.clear()
            with self.cv:
                if self.ended:
                    return
                at, epoch, res, line = time.time(), self.epoch, self.table(), self.line()
            try:
                P.write_file(os.path.join(self.dir, NOW), json.dumps({'at': round(at, 3), 'resources': res, 'line': line}, ensure_ascii=False) + '\n')
                self.record(res, epoch)
            except (OSError, ValueError) as e:      # ValueError: a text that is no UTF-8; this thread must go on
                self.log(f'warning: {NOW} is not written: {e}')

    def record(self, res, epoch):
        """R/use/res.json: the totals, for whoever asks the kernels above (aos-spec/proc/kernel/costs/use, record.md)."""
        lines = [{U.WHAT: r['name'], U.USED: r['used'], U.SUM: U.SUM_SAME,
                  **{key: r[f] for key, f in ((U.MAX, 'max'), (U.UNIT, 'unit'), (U.SPENT, 'spent')) if r[f] is not None},
                  **({U.NOTE: f'{r["waiting"]} in line'} if r['waiting'] else {})} for r in res]
        why = aos_userec.write(self.root, DOMAIN, lines, epoch)
        if why:
            self.log('warning: ' + why)

    def use_lines(self):
        """The lines of kernel.use/v1: a total of each resource, then one for each that holds or waits."""
        with self.cv:
            res, line = self.table(), self.line()
        out = [U.line(self.epoch, self.root, None, r['name'], sum=U.SUM_WHO, used=r['used'], unit=r['unit'],
                      **({'max': r['max']} if r['max'] is not None else {})) for r in res]
        return out + [U.line(self.epoch, self.root, e['from'], e['name'], e['n'], state=e['state'], since=int(e['since']),
                             used=e['amount'] if e['state'] == HELD else 0, unit=self.kinds.get(e['name'], {}).get('unit'), note=e['note']) for e in line]

    def keep(self):
        """(under cv) Write kinds.json."""
        P.write_file(os.path.join(self.dir, KINDS), json.dumps(self.kinds, ensure_ascii=False, indent=1) + '\n')

    # ----- life -----
    def status(self):
        with self.cv:
            return 'stopping' if self.stopping else 'busy' if self.q else 'idle'

    def up(self):
        self.log(f'up: {self.root}, {len(self.kinds)} resources; no place is kept from before: numbers start at 1')
        self.writing = threading.Thread(target=self.writer, daemon=True)
        self.writing.start()
        self.changed()

    def stop(self):
        with self.cv:
            self.stopping = True
            self.dispatch()

    def wait_done(self):
        end = time.time() + STOP_WAIT
        with self.cv:
            while self.q and time.time() < end:
                self.cv.wait(0.1)

    def close(self):
        """now.json goes: it says how things are, and nothing is given any more. The record keeps the last totals."""
        with self.cv:
            self.ended = True
            epoch, res = self.epoch, self.table()
        self.changed()
        self.writing.join(2)
        self.record(res, epoch)
        try:
            os.unlink(os.path.join(self.dir, NOW))
        except OSError:
            pass
