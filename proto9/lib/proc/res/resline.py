# resline.py: the words of a resource kernel but take, tell and drop -- ls, queue, set, rm, hold, go, move-to, status, help. A mixin of respart.ResPart.
import secrets
import time

from aos_args import UsageError
import aos_lib as L
from resbase import BAD, DOMAIN, INT_RE, NOT_NOW, OK, WAITING, HELD, bad, kind_name, parse, say, text, whole
from reshelp import HELP

FROM = {'--from': True}
SET = {**FROM, '--max': True, '--unit': True, '--says': True}


def cell(x):
    return '-' if x is None else str(x)


class LineMixin:
    def dom(self, argv, stdin, out):
        try:
            rc = L.help_at(argv, HELP, out, DOMAIN) if argv else None
            if rc is not None:
                return rc
            word = getattr(self, 'h_' + argv[0].replace('-', '_'), None) if argv and argv[0].replace('-', '').isalpha() and '_' not in argv[0] else None
            if word is None:
                raise L.unknown_word(argv[0] if argv else '', HELP, DOMAIN)
            return word(argv[1:], stdin, out)
        except UsageError as e:
            return say(out, BAD, self.fail_text(str(e)))

    def known(self, name, what):
        """(under cv) The resource of that name, else exit 2 with the names there are."""
        if name not in self.kinds:
            raise bad(what, f'no resource "{name}" here; there is: ' + (', '.join(sorted(self.kinds)) or 'none yet'))
        return self.kinds[name]

    def one_name(self, argv, what, flags, some=False):
        """The words <name>, or none of them with some. -> (name or None, flags)"""
        words, o = parse(argv, what, flags)
        if len(words) != 1 and not (some and not words):
            raise bad(what, 'give one <name>')
        return (kind_name(words[0], what) if words else None), o

    def h_ls(self, argv, stdin, out):
        name, _ = self.one_name(argv, 'ls', {}, some=True)
        with self.cv:
            if name is not None:
                self.known(name, 'ls')
            res = [r for r in self.table() if name in (None, r['name'])]
        for r in res:
            out.write('\t'.join([r['name'], str(r['used']), cell(r['max']), str(r['waiting']), cell(r['unit']),
                                 'hold' if r['hold'] else 'open', cell(r['says'])]) + '\n')
        return OK

    def h_queue(self, argv, stdin, out):
        name, _ = self.one_name(argv, 'queue', {}, some=True)
        with self.cv:
            if name is not None:
                self.known(name, 'queue')
            line, now = [e for e in self.line() if name in (None, e['name'])], time.time()
        for e in line:
            out.write('\t'.join([str(e['n']), e['state'], str(int(now - e['since'])), e['name'], str(e['amount']), e['from'],
                                 cell(e['spent']), cell(e['note'])]) + '\n')
        return OK

    def h_status(self, argv, stdin, out):
        if argv:
            raise bad('status', 'it takes nothing')
        return say(out, OK, self.status())

    def h_set(self, argv, stdin, out):
        name, o = self.one_name(argv, 'set', SET)
        new = {f: text(o['--' + f], 'set', '--' + f) for f in ('unit', 'says') if '--' + f in o}
        if '--max' in o:
            new['max'] = None if o['--max'] == 'none' else whole(o['--max'], 'set', '--max')
        with self.cv:
            old = self.kinds.get(name)
            self.put(name, {**(old or {'max': None, 'unit': None, 'says': None, 'hold': False}), **new})
            k = self.kinds[name]
        self.log(f'set by {o["--from"]}: "{name}" max {cell(k["max"])}')
        return say(out, OK, f'{"changed" if old else "declared"} "{name}": max {cell(k["max"])}')

    def put(self, name, kind):
        """(under cv) One resource changed, or gone (None). When it cannot be kept, it stays as it was."""
        old = dict(self.kinds)
        if kind is None:
            del self.kinds[name]
        else:
            self.kinds[name] = kind
        try:
            self.keep()
        except OSError:
            self.kinds = old
            raise
        self.dispatch()

    def h_rm(self, argv, stdin, out):
        name, o = self.one_name(argv, 'rm', FROM)
        with self.cv:
            self.known(name, 'rm')
            if any(e['name'] == name for e in self.q):
                return say(out, NOT_NOW, self.fail_text(f'rm: "{name}" is held by {len(self.of(name, HELD))} and '
                                                        f'{len(self.of(name, WAITING))} wait; nothing done'))
            self.put(name, None)
            if self.gone.pop(name, None) is not None:      # declared again it counts from 0: no "spent" may fall in an epoch
                self.epoch = secrets.token_hex(4)
        self.log(f'rm by {o["--from"]}: "{name}"')
        return say(out, OK, f'removed "{name}"')

    def gate(self, argv, what, hold, out):
        name, o = self.one_name(argv, what, FROM)
        with self.cv:
            self.put(name, {**self.known(name, what), 'hold': hold})
        self.log(f'{what} by {o["--from"]}: "{name}"')
        return say(out, OK, f'"{name}": ' + ('no more places are given' if hold else 'places are given'))

    def h_hold(self, argv, stdin, out):
        return self.gate(argv, 'hold', True, out)

    def h_go(self, argv, stdin, out):
        return self.gate(argv, 'go', False, out)

    def one_waiting(self, n):
        """(under cv) -> (the entry n that waits, ''), else (None, why not)."""
        e = next((e for e in self.q if e['n'] == n), None)
        if e is None:
            return None, f'there is no {n} in the line'
        if e['state'] == HELD:
            return None, f'{n} holds its place already ("{e["name"]}", from {e["from"]})'
        return (None, f'{n} is leaving already') if e['end'] is not None else (e, '')

    def h_move_to(self, argv, stdin, out):
        words, o = parse(argv, 'move-to', FROM)
        if not 1 <= len(words) <= 2 or len(words) == 2 and not INT_RE.match(words[1]):
            raise bad('move-to', 'give <number> [<position>], a whole number: 0 first, -1 last')
        n, pos = whole(words[0], 'move-to', '<number>', 1), int(words[1]) if len(words) == 2 else 0
        with self.cv:
            e, why = self.one_waiting(n)
            if e is None:
                return say(out, NOT_NOW, self.fail_text(f'move-to: {why}; nothing done'))
            line = self.of(e['name'], WAITING)
            was = line.index(e)
            line.remove(e)
            at = max(0, min(len(line), pos if pos >= 0 else len(line) + 1 + pos))
            line.insert(at, e)
            self.q[:] = [x for x in self.q if x not in line] + line      # only the order within one resource counts
            self.dispatch()
        self.log(f'move-to by {o["--from"]}: {n} ("{e["name"]}") from {was} to {at} of {len(line)}')
        return say(out, OK, f'{n} is {at} of {len(line)} waiting for "{e["name"]}" now (0 = first; it was {was})')
