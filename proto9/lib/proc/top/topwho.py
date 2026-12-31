# topwho.py: aos-top --live's meters (one bar for each shared thing, always in the same place below CPU and Mem) and its table of who used what, one line each.
"""A mixin of toplive.View, beside topview.py. Nothing here moves by itself: a meter keeps its place once it was seen, the lines are in the order of the tree
and never sorted by use, and who does nothing now keeps the line for a while."""
import curses
import time

from topfmt import age, fit, size
from topuse import ALL
from topview import counted

METERS = ('llm', 'day', 'you', 'other', 'slot', 'box', 'score')      # the order of the bars; a thing of another source has none
BARS = ('llm', 'you', 'other')      # those there before anyone chose
KEEP = 600.0      # seconds a line stays after its last use
LABEL = 28        # cells of the longest name of a meter
#        key: (title, width, what it is). Those of a cost are today's
USED = {
    'calling': ('CALLING', 7, 'model calls going on now'),
    'waiting': ('WAITING', 7, 'calls and slots it waits for now'),
    'calls': ('CALLS', 6, 'model calls today'),
    'in': ('TOK-IN', 6, 'tokens into models today'),
    'out': ('TOK-OUT', 7, 'tokens out of models today'),
    'asks': ('ASKS', 5, 'questions to the user today'),
    'notes': ('NOTES', 5, 'things told to the user today'),
    'slots': ('SLOTS', 5, 'eca slots held now'),
    'cpu': ('CPU%', 6, 'CPU now'),
    'mem': ('MEM', 6, 'memory now'),
    'right': ('RIGHT', 5, 'how often it was right when tested'),
}
COLUMNS_OF = {'llm': ('calling', 'waiting'), 'you': ('asks', 'notes'), 'slot': ('slots',)}
DOING = 12        # cells the last column, what it does now, needs to be there


def share(r):
    """How much of its limit a record has used, 1 = all; None without a limit."""
    most = r['max'] if r['max'] is not None else r['warn']
    return None if r['used'] is None or not most else r['used'] / most


def level(part):
    """The colour of a part of a limit."""
    return curses.color_pair(3 if part >= 1 else 4 if part >= .8 else 1)


class Who:
    # ----- the bars -----
    def keep_meters(self):
        """The newest record of each shared thing seen since the view began; what is told no more stays, without a number."""
        for r in self.meters.values():
            r.update(used=None, state='not told now', note='')
        self.meters.update({r['what']: dict(r) for r in self.records if r['who'] == ALL and r['src'] in METERS})

    def meter_list(self):
        """Every bar there is to choose from."""
        some = [r for r in self.meters.values() if r['src'] in self.uses and (r['src'] != 'box' or r['max'] is not None)]
        return sorted(some, key=lambda r: METERS.index(r['src']))      # else as first seen

    def chosen(self, r):
        return self.bars.get(r['what'], r['src'] in self.bar_kinds)

    def draw_meters(self, y, found, label, width, room):
        """One line each from y on, at most room of them; -> the next free line."""
        cut = len(found) > room
        for r in found[:room - cut]:
            part = share(r)
            most = r['max'] if r['max'] is not None else r['warn']
            number = '' if r['used'] is None else self.amount(r['used'], r['unit']) + (f' of {counted(most, r["unit"])}' if most is not None else '')
            self.bar(y, r['what'], part, '', width, label, self.whose(r['src'], r['what']), 0 if part is None else level(part))
            self.put(y, width + 1, ', '.join(x for x in (number, r['state'], r['note']) if x), curses.A_BOLD if number else curses.A_DIM)
            y += 1
        if cut:
            self.put(y, 1, f'and {len(found) - room + 1} more (s: choose what to see)', curses.A_DIM)
            y += 1
        return y

    # ----- the table -----
    def add_up(self, records, rows):
        """-> {who: {'used': {key: number}, 'part': {key: the most used part of a limit}, 'doing': [records]}}"""
        out = {}
        for r in records:
            if r['who'] == ALL:
                continue
            one = out.setdefault(r['who'], {'used': {}, 'part': {}, 'doing': []})
            used = one['used']
            if r['src'] in ('tool', 'other'):
                one['doing'].append(r)
                if r['state'] == 'waiting':
                    used['waiting'] = used.get('waiting', 0) + 1
                continue
            key = r.get('cost') or {'llm': 'calling', 'slot': 'slots', 'box': 'mem', 'score': 'right'}[r['src']]
            if r['src'] in ('llm', 'slot'):
                key = 'waiting' if r['state'] == 'waiting' else key
                used[key] = used.get(key, 0) + 1
            elif r['used'] is not None and key == 'right':
                used[key] = min(used.get(key, 100), r['used'])
            elif r['used'] is not None and not r.get('model'):      # one model's use is in the whole
                used[key] = used.get(key, 0) + r['used']
            if share(r) is not None:
                one['part'][key] = max(one['part'].get(key, 0), share(r))
        for path, row in rows.items():
            if row.get('busy') and 'agent' in row['kinds']:
                out.setdefault(path, {'used': {}, 'part': {}, 'doing': []})
        return out

    def who_lines(self):
        rows, records = self.named()
        now, uses = time.time(), self.add_up(records, rows)
        brief = {w for w, one in uses.items() if w not in rows and all(r['src'] == 'other' for r in one['doing']) and not set(one['used']) - {'waiting'}}
        self.last.update({w: 0 if w in brief else now for w in uses})      # who only held or awaited a place, and is no proc, goes with it
        self.last = {w: at for w, at in self.last.items() if w in uses or now - at < KEEP and (w in rows or not w.startswith(self.kernel + '/'))}
        order = {p: n for n, p in enumerate(rows)}
        text, out = self.text.lower(), []
        for who in sorted(self.last, key=lambda w: order.get(w, len(order))):      # who is no proc of the tree comes last, as first seen
            if not self.visible(who):
                continue
            one, row = uses.get(who) or {'used': {}, 'part': {}, 'doing': []}, rows.get(who)
            used = one['used']
            for key in ('cpu', 'mem'):
                if row and row.get(key) is not None:
                    used[key] = row[key]
            doing = sorted(one['doing'], key=lambda r: (r['state'] == 'waiting', r['since'] or 0))
            said, waits = '', bool(doing) and doing[-1]['state'] == 'waiting'
            if doing:
                r = doing[-1]
                much = counted(r['used'], r['unit']) if r['src'] == 'other' and (r['unit'] or r['used'] != 1) else ''
                parts = 'waits for' if waits else '', much, r['what'], age(now - r['since']) if r['since'] else '', f'(+{len(doing) - 1})' if len(doing) > 1 else '', r['note']
                said = ' '.join(x for x in parts if x)
            line = {'key': who, 'path': who, 'name': self.short(who), 'used': used, 'part': one['part'], 'doing': said, 'waits': waits}
            busy = bool(doing or row and row.get('busy') or any(k in used for k in ('calling', 'waiting')))
            if (busy or not self.busy_only) and (text in line['name'].lower() or text in said.lower()):
                out.append(line)
        there = {r['src'] for r in self.meters.values()} & self.uses      # the columns of a shared thing are there before anyone uses it
        self.seen_used |= {k for x in out for k in x['used']}.union(*(COLUMNS_OF.get(s, ()) for s in there))
        return self.holes() + out

    def used_cell(self, line, key):
        n = line['used'].get(key)
        if n is None:
            return '-'
        return f'{n:g}%' if key == 'right' else size(n, 1024) if key == 'mem' else f'{n:.1f}' if key == 'cpu' else self.amount(n, 'tok' if key in ('in', 'out') else '')

    def draw_who(self, y, rows, cols):
        """The table from line y on; -> what the cursor's line is about, for the line below the table."""
        lines = self.who_lines()
        fields = [(k, *USED[k][:2]) for k in USED if k in self.seen_used]
        while fields and 16 + sum(f[2] + 1 for f in fields) > cols:
            fields.pop()
        room = cols - sum(f[2] + 1 for f in fields)
        name = max(4, min(max([15] + [len(x['name']) + 1 for x in lines if 'used' in x]), room, max(24, room - DOING - 1)))
        more = room - name - 1
        self.put(y, 0, fit('WHO', name), curses.color_pair(6))
        x = name + 1
        for _, title, width in fields:
            self.put(y, x, fit(title, width, True), curses.color_pair(6))
            x += width + 1
        if more >= DOING:
            self.put(y, x, fit('DOING', more), curses.color_pair(6))
        body = max(1, rows - y - 3)
        at = self.cursor(lines, body)
        kinds = {r['path']: r['kinds'] for r in self.rows}
        for n, line in enumerate(lines[self.first:self.first + body], self.first):
            row, here = y + 1 + n - self.first, curses.color_pair(7) if n == at else 0
            if here:
                self.put(row, 0, '', here)
            if line.get('hole'):
                self.put(row, 0, '! ' + line['sum'], here or curses.color_pair(3))
                continue
            self.put(row, 0, fit(line['name'], name, keep_end=True), here or self.tint(line['path'], kinds.get(line['path'], ())))
            x = name + 1
            for key, _, width in fields:
                cell, part = self.used_cell(line, key), line['part'].get(key)
                tint = level(part) if part is not None else curses.color_pair(4) if key == 'waiting' else 0
                self.put(row, x, fit(cell, width, True), here or (curses.A_DIM if cell in ('-', '0', '0.0') else tint))
                x += width + 1
            if more >= DOING:
                self.put(row, x, line['doing'], here or (curses.color_pair(4) if line['waits'] else 0))
        if not lines:
            self.put(y + 1, 2, 'Nothing now.' if self.got else '', curses.A_DIM)
        here = lines[at] if lines else {}
        return ' '.join(x for x in (here.get('path'), here.get('doing')) if x)
