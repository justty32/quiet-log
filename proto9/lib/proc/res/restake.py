# restake.py: take and tell -- a place held by one open request, from the line to its return. A mixin of respart.ResPart.
# A place is given back when the request that holds it is gone, whatever the reason: nobody has to say it.
import os
import threading
import time

import platchan
import proclib as P
from resbase import BLOCKED, HELD, NOT_NOW, OK, WAITING, bad, kind_name, parse, say, text, whole

TAKE = {'--from': True, '--note': True, '--nowait': False, '--again': False}
TELL = {'--amount': True, '--spent': True, '--note': True}


class TakeMixin:
    def h_take(self, argv, stdin, out):
        words, o = parse(argv, 'take', TAKE, named=True)
        if len(words) != 1:
            raise bad('take', 'give one <name>[=<amount>]')
        name, eq, amount = words[0].partition('=')
        name, amount = kind_name(name, 'take'), whole(amount, 'take', '<amount>', 1) if eq else 1
        note = text(o['--note'], 'take', '--note') if '--note' in o else None
        with self.cv:
            self.known(name, 'take')
            self.n += 1
            e = {'n': self.n, 'state': WAITING, 'name': name, 'amount': amount, 'from': o['--from'], 'since': time.time(),
                 'spent': None, 'note': note, 'key': None, 'end': None}
            self.q.append(e)
            if '--again' in o and not self.stopping:
                self.give(e)
            self.dispatch()
            if e['state'] == WAITING and e['end'] is None and '--nowait' in o:
                e['end'] = NOT_NOW, self.fail_text(f'no place of "{name}" now (--nowait)')
        try:
            end = self.wait_given(e, out)
            if end is not None:
                return say(out, *end)
            out.write(f'place {e["n"]} {e["key"]}\n')
            return self.keep_place(e, stdin, out)
        finally:
            self.leave(e)

    def wait_given(self, e, out):
        """-> None once it is given, else (exit code, text)."""
        with self.cv:
            while e['state'] == WAITING:
                if e['end'] is not None:
                    return e['end']
                if P.hung_up(out):
                    return OK, ''
                self.cv.wait(0.2)
        return None

    def keep_place(self, e, stdin, out):
        """Until the caller is gone, or this kernel stops. watch wakes it at once; the look every 0.5 s is a backstop."""
        threading.Thread(target=self.watch, args=(stdin, os.dup(stdin.fileno())), daemon=True).start()
        with self.cv:
            while not self.stopping and not P.hung_up(out):
                self.cv.wait(0.5)
            return say(out, NOT_NOW, self.fail_text('stopping')) if self.stopping else OK

    def watch(self, stdin, fd):
        try:
            for _ in stdin:      # the caller may close its writing half first: that is no leaving
                pass
            platchan.wait_hung_up(fd)
        except (OSError, ValueError):
            pass
        finally:
            os.close(fd)
        with self.cv:
            self.cv.notify_all()

    def leave(self, e):
        with self.cv:
            self.q.remove(e)
            if e['spent'] is not None:
                self.gone[e['name']] = self.gone.get(e['name'], 0) + e['spent']
            self.dispatch()

    def h_tell(self, argv, stdin, out):
        words, o = parse(argv, 'tell', TELL)
        if len(words) != 2 or not o:
            raise bad('tell', 'give <number> <key> and at least one of --amount, --spent, --note')
        n = whole(words[0], 'tell', '<number>', 1)
        new = {f[2:]: whole(o[f], 'tell', f, least) for f, least in (('--amount', 1), ('--spent', 0)) if f in o}
        if '--note' in o:
            new['note'] = text(o['--note'], 'tell', '--note')
        with self.cv:
            e = next((e for e in self.q if e['n'] == n and e['state'] == HELD), None)
            why = (f'nobody holds place {n}' if e is None else f'that is not the key of place {n}' if e['key'] != words[1]
                   else f'place {n} is of {e["amount"]}; take another for more' if new.get('amount', 0) > e['amount']
                   else f'place {n} had spent {e["spent"]} already' if new.get('spent', e['spent'] or 0) < (e['spent'] or 0) else '')
            if why:
                return say(out, NOT_NOW, self.fail_text(f'tell: {why}; nothing done'))
            e.update(new)
            self.dispatch()
        return OK

    def h_drop(self, argv, stdin, out):
        words, o = parse(argv, 'drop', {'--from': True})
        if not words:
            raise bad('drop', 'give the number of one that waits')
        n, reason = whole(words[0], 'drop', '<number>', 1), ' '.join(' '.join(words[1:]).split())
        with self.cv:
            e, why = self.one_waiting(n)
            if e is None:
                return say(out, NOT_NOW, self.fail_text(f'drop: {why}; nothing done'))
            e['end'] = BLOCKED, self.fail_text(f'dropped by {o["--from"]}' + (f': {reason}' if reason else ''))
            self.dispatch()
        self.log(f'drop by {o["--from"]}: {n} ("{e["name"]}", from {e["from"]}): {reason or "-"}')
        return say(out, OK, f'dropped {n}; it gets 5')
