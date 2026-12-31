# ecaa2apace.py: eca-a2a's putting in at the pace the CLI's inbox takes: portions, what the CLI dropped goes in again, nothing twice.
# "The CLI's inbox has a limit" in aos-spec/agent/eca/eca-a2a. Claude Code drops what comes too fast (seen with 2.1.358: 30
# messages at once from one process, then about one every 2 s; at most 50 waiting, whoever sent them) and tells the sender nothing. Two things
# say what became of a message: the CLI ends the connection only when it has read it all (ecaa2awire.deliver), and it writes each
# message it queues into its conversation file at once ("conv" of the start line), also in the middle of a turn or behind an open menu.
# So: read, and not in that file after SETTLE_S: dropped. Not read, or no such file: not known, never put in again.
import os
import time

import ecaa2a as A
from ecaa2awire import deliver

PORTION = 25               # messages put in at once at most, and what the pace saves up to
PER_S = 0.5                # messages a second the CLI takes over time
QUEUE_MAX = 45             # messages of ours in the CLI's queue at most (put in, no receipt yet)
SETTLE_S = 5.0             # after the CLI has read a portion: until what is not in its conversation file counts as dropped
LOOK_S = 0.5               # how often that file is looked at
PING_S = 20.0              # the CLI had not read a portion: how often it is asked again whether it reads
PAUSE_S = 20.0             # after a drop: until the next portion
TRIES = 3                  # portions in a row an idle CLI dropped whole: then it takes nothing (more than the minute its limit looks back)


def queued(conv, pos, acks):
    """Which of the messages acks (receipt ids) the CLI has written into its conversation file conv from byte pos on; None when the
    file cannot be read (a new conversation has none before its first message)."""
    left, found, tail = set(acks), set(), b''
    try:
        with open(conv, 'rb') as fh:
            fh.seek(pos)
            while left and (part := fh.read(1 << 20)):
                data = tail + part
                hit = {a for a in left if b'aos-' + a.encode() + b'\\"' in data}
                found |= hit
                left -= hit
                tail = data[-64:]
    except OSError:
        return None
    return found


class Feed:
    """The messages of a round on their way into the CLI's inbox. rest: those not in the CLI's hands, in order; out: the receipt ids
    of those that are, no receipt seen; portion: the last one put in, while it is not known what the CLI did with it ({"acks",
    "conv", "pos", "read": when the CLI had read it, or None: not known}). step() does what is due."""

    def __init__(self, root, msgs, had=()):
        """msgs: [{"ack", "data": its line for the socket, "item"}], the round's messages without a receipt, in order. had: the entries of
        X/eca/a2a/put for those of them an earlier try put in: what became of these is asked first."""
        self.root, self.known = root, {m['ack']: m for m in msgs}
        self.out = {e['ack'] for e in had}
        self.rest = [m for m in msgs if m['ack'] not in self.out]
        self.portion, self.look, self.ping = None, 0.0, 0.0
        self.saved, self.at, self.after, self.vain = float(PORTION), time.monotonic(), 0.0, 0
        conv = next((e['conv'] for e in had if e.get('conv')), '')
        told = [e for e in had if conv and e.get('conv') == conv]
        if told:
            self.portion = {'acks': [e['ack'] for e in told], 'conv': conv, 'pos': min(e.get('pos') or 0 for e in told), 'read': None}

    @property
    def unread(self):
        """The CLI has not read the last portion, as far as is known."""
        return bool(self.portion and self.portion['read'] is None)

    def step(self, path, conv, acked, busy):
        """path: the CLI's inbox now; conv: its conversation file ('' not known); acked: the receipts seen; busy: does it work.
        -> (whether a portion went in now, why it cannot go on or ''). OSError when the inbox cannot be reached."""
        now = time.monotonic()
        self.saved, self.at = min(PORTION, self.saved + (now - self.at) * PER_S), now
        self.out -= acked
        if self.portion:
            self.judge(path, acked, busy, now)
            if self.vain >= TRIES:
                return False, f'the CLI, idle, dropped all it was given {TRIES} times in a row: it takes no messages now'
        n = min(PORTION, len(self.rest))
        if self.portion or not n or now < self.after or self.saved < n or len(self.out) + n > QUEUE_MAX:
            return False, ''
        self.put(path, conv, n, now)
        return True, ''

    def put(self, path, conv, n, now):
        """The next n go in; first into X/eca/a2a/put: an adapter killed right after still leaves what it put in."""
        some, self.rest = self.rest[:n], self.rest[n:]
        acks = [m['ack'] for m in some]
        try:
            pos = os.path.getsize(conv) if conv else 0
        except OSError:
            pos = 0
        mine = [dict({'id': m['item']['id'], 'sha': m['item'].get('sha'), 'ack': m['ack']}, **({'conv': conv, 'pos': pos} if conv else {}))
                for m in some if m['item'].get('id')]
        again = {e['id'] for e in mine}
        if mine:
            A.put_change(self.root, mine, lambda e: e.get('id') in again)
        try:
            read = deliver(path, b''.join(m['data'] for m in some))
        except OSError:
            A.put_change(self.root, drop=lambda e: e.get('ack') in acks)
            self.rest = some + self.rest
            raise
        self.saved -= n
        self.out |= set(acks)
        self.portion = {'acks': acks, 'conv': conv, 'pos': pos, 'read': time.monotonic() if read else None}
        self.look, self.ping = now, now + SETTLE_S

    def judge(self, path, acked, busy, now):
        """What did the CLI do with the last portion: portion goes when that is known; what it dropped is in rest again."""
        p = self.portion
        left = [a for a in p['acks'] if a not in acked]
        if left and now >= self.look:
            self.look = now + LOOK_S
            seen = queued(p['conv'], p['pos'], left) if p['conv'] else None
            left = [a for a in left if a not in (seen or ())]
            if seen and p['read'] is None:
                p['read'] = now
            if left and p['read'] is None and now >= self.ping:
                self.ping = now + PING_S
                try:      # an empty connection: it ends once the CLI has read what came before it
                    p['read'] = time.monotonic() if deliver(path, b'') else None
                except OSError:
                    pass
            elif left and seen is not None and p['read'] is not None and now - p['read'] >= SETTLE_S:
                self.dropped(left, len(left) == len(p['acks']) and not busy, now)
                return
        elif left:
            return
        if not left:
            self.portion, self.vain = None, 0

    def dropped(self, acks, vain, now):
        gone = set(acks)
        A.put_change(self.root, drop=lambda e: e.get('ack') in gone)
        self.out -= gone
        back = {m['ack'] for m in self.rest} | gone
        self.rest = [m for a, m in self.known.items() if a in back]      # known: in the round's order
        self.portion, self.vain = None, self.vain + 1 if vain else 0
        self.saved, self.after = 0.0, now + PAUSE_S
