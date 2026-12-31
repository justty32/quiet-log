# topyou.py: aos-top --live's records of the user's own attention: what was asked and told today and its limit, by requests to the node that keeps it.
"""You.records gives records as topuse.py describes them. It asks `attention readings`, `limit status`, `ls` and `status`, which change nothing, and reads
no file of the node. A node that does not answer, or has no attention, gives no record and no word.
Today is the UTC day, as attention counts it. Only a limit by day over all makes the node tell a sum of today; without one the sum told is the one
since its counting began ('in all'). What was shown another way (`attention record`) counts too. An asker is known by an item the node still keeps or by a
limit of its own: one that only recorded is in the sums and has no line."""
import json
import os
import time

import aos_req
from topuse import ALL, put_max, record

NODE = 'kernel/procs/user'      # below the watched kernel: the node asked when no other is named
EVERY = 10.0      # seconds an answer is kept
WAIT = 2.0        # seconds for one request: the tree waits for it
ASKERS = 20       # lines of askers, those with the latest items: each costs up to two requests
COSTS = ('asks', 'notes')      # what is counted: a cost in its limits, and a key of its readings
DAY, EACH = 'day', 'each'      # words of its limits


class You:
    def __init__(self):
        self.node, self.at, self.kept = None, 0, []

    def ask(self, *words):
        """-> the answer, or None when there is none."""
        code, text = aos_req.capture(self.node, ['attention', *words], timeout=WAIT)
        return text if code == 0 else None

    def records(self, node):
        if node != self.node or time.monotonic() - self.at > EVERY:
            self.node, self.kept = node, []
            self.kept = self.look() if os.path.isdir(node) else []
            self.at = time.monotonic()
        return list(self.kept)

    def limits(self, *who):
        """-> [(row, used)] of its limits by day on COSTS; None when they are not told."""
        text, out = self.ask('limit', 'status', *who), []
        for line in (text or '').splitlines():
            _, row, used = (line.split('\t') + ['', ''])[:3]
            try:
                row = json.loads(row)
                if row['cost'] in COSTS and row['per'] == DAY:
                    out.append((row, float(used.removeprefix('used '))))
            except (ValueError, TypeError, KeyError):
                continue
        return None if text is None else out

    def askers(self, rows):
        """Who has an item there, the latest first, and who has a limit of its own."""
        items = [x.split('\t') for x in (self.ask('ls', '--state', 'all') or '').splitlines()]
        return list(dict.fromkeys([r['who'] for r, _ in rows if r['who'] not in (ALL, EACH)] + [x[5] for x in reversed(items) if len(x) > 6]))[:ASKERS]

    def asked(self, who):
        """-> (asks today, asks waiting) of one asker; None when not told."""
        for line in (self.ask('status', '--from', who) or '').splitlines():
            if line.startswith(f'you ({who}): asks '):
                numbers = [x for x in line[len(f'you ({who}): asks '):].replace(',', '').split() if x.isdigit()]
                return (int(numbers[0]), int(numbers[1])) if len(numbers) == 2 else None
        return None

    def look(self):
        try:
            sums = json.loads(self.ask('readings') or 'null')
            sums = {k: int(sums[k]) for k in (*COSTS, 'waiting')}
        except (ValueError, TypeError, KeyError):
            return []
        rows, by_who = self.limits(), {}
        for who in self.askers(rows or []):
            asked = self.asked(who)
            if asked is None:
                continue
            own = self.limits('--from', who) if any(r['who'] != ALL for r, _ in rows or ()) else []
            notes = [used for r, used in own or () if r['cost'] == 'notes' and r['who'] in (EACH, who)]
            by_who[who] = {'asks': asked[0], 'notes': notes[0] if notes else 0, 'waiting': asked[1]}
        out = []
        for cost in COSTS:
            out += self.lines(cost, sums, rows or [], by_who)
        out[0]['state'] = f"{sums['waiting']} waiting"
        if rows is None:
            out[0]['note'] = 'its limits cannot be read'
        return out

    @staticmethod
    def lines(cost, sums, rows, by_who):
        """The records of one cost: today's sum and each asker's part, and the sum so far when today's is not told."""
        rows = [(r, used) for r, used in rows if r['cost'] == cost]
        today = [used for r, used in rows if r['who'] == ALL]
        total, each = record('you', f'you: {cost} today', ALL, used=today[0] if today else None), record('you', '', EACH)
        for r, _ in rows:
            if r['who'] in (ALL, EACH):
                put_max(total if r['who'] == ALL else each, r)
        most = each['warn'] if each['max'] is None else each['max']
        total['note'] = f'at most {most:,} each' if most is not None else '' if today else 'the sum is not told'
        parts = []
        for who, n in by_who.items():
            waiting = n['waiting'] if cost == 'asks' else 0
            if n[cost] or waiting:
                one = record('you', total['what'], who, used=n[cost], cost=cost, note=f'{waiting} waiting' if waiting else '', **{k: each[k] for k in ('max', 'warn')})
                for r, _ in rows:
                    if r['who'] == who:
                        put_max(one, r)
                parts.append(one)
        so_far = [] if today else [record('you', f'you: {cost} so far', ALL, used=sums[cost])]
        return so_far + ([total, *parts] if today or parts or most is not None else [])
