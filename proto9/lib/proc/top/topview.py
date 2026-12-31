# topview.py: aos-top --live's views of the records of use (topuse.py) by agent and by kernel, and what topwho.py's table shares with them.
"""A mixin of toplive.View. A line is a dict: key (what the cursor keeps to), indent, cells (texts for FIELDS), used and max (for the bar), src (whose colour it has)."""
import curses
import os
import time

import topuse
from aos_shown import apart, tail
from topfmt import age, fit, load, size

FIELDS = (('used', 'USED', 5, True), ('max', 'MAX', 5, True), ('state', 'STATE', 7, False), ('for', 'FOR', 5, True), ('note', 'NOTE', 10, False))
AI = ('llm', 'day', 'slot')      # the sources that count what a model or a coding CLI does
WHO_WIDTH = 20      # of a name that is no proc of this tree


def amount(n, unit):
    if n is None:
        return '-'
    if unit == '%':
        return f'{n:g}%'
    return size(n, 1024) if unit == 'B' else size(n) if unit == 'tok' or n >= 10000 else f'{n:g}'


def counted(n, unit):
    """amount, with a unit of a resource's own behind it: 20 GB."""
    return amount(n, unit) + (f' {unit}' if unit not in ('', 'B', '%', 'tok') else '')


class Records:
    def short(self, who):
        """A proc by its id, with the ids above it while another has the same end; a name that is no proc of this tree as it was given."""
        if who == self.kernel:
            return os.path.basename(who)
        if who not in self.names:
            return self.aparts.get(who) or tail(who, WHO_WIDTH)
        parts = self.names[who].split('/')
        for n in range(1, len(parts) + 1):
            end = '/'.join(parts[-n:])
            if sum(('/' + x).endswith('/' + end) for x in self.names.values()) == 1:
                return end
        return self.names[who]

    def visible(self, who):
        """Is who in the subtrees to see? A name that is no proc of this tree always is."""
        rel = self.names.get(who)
        if rel is None:
            return True
        if self.under:
            return any(u in rel.split('/') or (rel + '/').startswith(u + '/') for u in self.under)
        return not any((rel + '/').startswith(h + '/') for h in self.hidden)

    amount = staticmethod(amount)

    def whose(self, src, what=''):
        """The colour of what a source counts: the user's (so is a resource named you...), or that of agents and models; 0 for any other."""
        return self.you if src == 'you' or what.startswith('you') else self.ai if src in AI else 0

    def named(self):
        """-> (the rows by path, the records of the ticked uses with who as the rows have it); sets what short() needs."""
        rows = {r['path']: r for r in self.rows}
        real = {os.path.realpath(p): p for p in rows}
        self.names = {p: self.rel(r) for p, r in rows.items()}
        real.update({rel: p for p, rel in self.names.items()})      # a caller may give its ids as its name
        records = [{**r, 'who': real.get(os.path.realpath(r['who']) if r['who'].startswith('/') else r['who'], r['who'])} for r in self.records if r['src'] in self.uses]
        for w in {r['who'] for r in records} - set(self.names):      # below a kernel that was not heard, or gone since
            if w.startswith(self.kernel + '/kernel/procs/'):
                self.names[w] = os.path.relpath(w, self.kernel).replace('kernel/procs/', '')
        self.aparts = apart([r['who'] for r in records if r['who'] not in self.names], WHO_WIDTH)
        return rows, records

    def holes(self):
        """A kernel that was not heard is first in each view: what it would have told is missing below."""
        text = self.text.lower()
        return [{'key': r['path'], 'path': os.path.dirname(os.path.dirname(os.path.dirname(r['path']))), 'name': '!', 'sum': r['hole'], 'part': None, 'hole': True}
               for r in self.rows if r.get('hole') and self.visible(r['path']) and text in r['hole'].lower()]

    def cursor(self, lines, body):
        """Keep the cursor to its line and the line on the screen; -> its place in lines."""
        keys = [str(x['key']) for x in lines]
        at = keys.index(self.at) if self.at in keys else min(self.index, max(0, len(keys) - 1))
        self.index, self.at, self.body, self.shown = at, keys[at] if keys else None, body, lines
        self.first = max(0, min(max(min(self.first, at), at - body + 1), len(keys) - body))
        return at

    def record_lines(self):
        """The lines of the view, filtered by the ticks, the text and Busy only."""
        rows, records = self.named()
        with_now = {r['who'] for r in records if r['src'] in topuse.NOW}
        records = [r for r in records if self.visible(r['who'])]
        text, out = self.text.lower(), self.holes()
        if self.by == 'agent':      # an agent that is busy is there even when no source knows what it uses
            order = [p for p, r in rows.items() if 'agent' in r['kinds'] and (r['busy'] or p in with_now)]
            by_who = dict(topuse.group(records, 'agent'))
            has = lambda p, some: any(r['src'] in some for r in by_who.get(p, ()))      # noqa: E731
            order += [p for p in by_who if p not in order and has(p, topuse.LASTING)]
            groups = [(p, by_who.get(p, [])) for p in order if self.visible(p) and (not self.busy_only or p in rows and rows[p]['busy'] or has(p, ('other',)))]
        else:
            order = list(rows)
            groups = sorted((g for g in topuse.group(records, self.by) if g[0] in rows), key=lambda g: order.index(g[0]))
            groups += topuse.group([r for r in records if r['src'] in topuse.LASTING and r['who'] not in rows], 'agent')      # below no kernel: by name
        for head, items in groups:
            row = rows.get(head)
            line = {'key': head, 'path': head, 'name': self.short(head), 'sum': '', 'part': None}
            if row:
                use = row['all'] if self.by == 'kernel' else row
                doing = f"{'busy' if row['busy'] else row.get('agent')} {self.cell(row, 'for')}"
                if self.by == 'kernel':
                    doing = f"{use['busy']} of {use['agents']}{'+' * ('agents' in use['short'])} busy"
                line.update(sum='{}, CPU {}, {}'.format(doing, *load(use)), busy=row['busy'])
            named = [{'key': (head, r['what'], n), 'path': head, 'name': r['what'], 'src': r['src'], **self.cells(r)} for n, r in enumerate(items)]
            if text:
                named = [x for x in named if text in ' '.join((x['name'], str(x['path']), *x['cells'].values())).lower()]
                if not named and text not in line['name'].lower():
                    continue
            out += [line, *named]
        return out

    def colour(self, line, rows):
        """The user's lines and those of agents and models each have their colour; 0 for any other."""
        if 'src' in line:
            return self.whose(line['src'], line['name'])
        return self.tint(line['path'], rows.get(line['path'], ()))

    def cells(self, r):
        """The texts of a record for FIELDS."""
        most = r['max'] if r['max'] is not None else r['warn']
        one = self.by != 'kernel' or r['who'] not in self.names      # below no kernel nothing is summed
        cells = {'state': r['state'] if one else f"by {r['n']}", 'for': age(time.time() - r['since']) if r['since'] else '-',
                 'note': r['note'] if one or r['unit'] == '%' else ''}
        if r['used'] is None:
            return {'cells': cells, 'part': None}
        cells.update(used=amount(r['used'], r['unit']), max='-' if most is None else amount(most, r['unit']))
        return {'cells': cells, 'part': r['used'] / most if most else None}

    def draw_records(self, y, rows, cols):
        """The table from line y on; -> what the cursor's line is about, for the line below the table."""
        lines = self.record_lines()
        fields = list(FIELDS)
        while len(fields) > 2 and 14 + sum(f[2] + 1 for f in fields) > cols:
            fields.pop()
        most = max([15] + [len(x['name']) + 2 for x in lines if 'cells' in x])
        room = cols - sum(f[2] + 1 for f in fields)
        name = max(4, min(most, room))
        more = room - name if fields[-1][0] == 'note' else 0
        self.put(y, 0, fit({'agent': 'AGENT / what', 'kernel': 'KERNEL / what'}[self.by], name), curses.color_pair(6))
        x = name + 1
        for key, title, width, right in fields:
            self.put(y, x, fit(title, width + (more if key == 'note' else 0), right), curses.color_pair(6))
            x += width + 1
        body = max(1, rows - y - 3)
        at = self.cursor(lines, body)
        kinds = {r['path']: r['kinds'] for r in self.rows}
        for n, line in enumerate(lines[self.first:self.first + body], self.first):
            row = y + 1 + n - self.first
            here = curses.color_pair(7) if n == at else 0
            part = line['part']
            tint = curses.color_pair(3 if part and part >= 1 else 4 if part and part >= .8 else 1)
            if here:
                self.put(row, 0, '', here)
            if 'sum' in line:      # a heading: its name, then the whole of it
                bar = '' if part is None else '[' + ('|' * round(min(1, part) * 10)).ljust(10) + '] '
                own = curses.color_pair(3) if line.get('hole') else self.colour(line, kinds) or curses.color_pair(5 if self.by == 'kernel' else 0)
                self.put(row, 0, line['name'], here or curses.A_BOLD | own)
                x = 2 if line.get('hole') else max(name + 1, len(line['name']) + 2)
                self.put(row, x, bar, here or tint)
                self.put(row, x + len(bar), line['sum'], here or curses.A_BOLD)
                continue
            self.put(row, 2, line['name'], here or self.colour(line, kinds), name - 2)
            x = name + 1
            for key, _, width, right in fields:
                text = line['cells'].get(key, '')
                attr = here or (tint if key == 'used' and part is not None else curses.color_pair(4) if text == 'waiting' else curses.A_DIM if text == '-' else 0)
                if text:
                    self.put(row, x, fit(text, width + (more if key == 'note' else 0), right), attr, width + more)
                x += width + 1
        if not lines:
            self.put(y + 1, 2, 'Nothing now.' if self.got else '', curses.A_DIM)
        here = lines[at] if lines else {}
        return ' '.join(str(x) for x in (here.get('path') or here.get('name'), here.get('cells', {}).get('note')) if x)
