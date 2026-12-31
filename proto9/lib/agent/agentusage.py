# agentusage.py: the usage of a running agent (aos-spec/agent/tokens); a mixin of agent.Agent.
# Reads a reply's "usage", keeps last and total (in, out, and cache_read, cache_write, fresh when given), fires the event
# llm, answers "agent tokens" (with the cache, turns and ctx numbers when known), and keeps the totals in X/use/self.json
# ("Who writes which name" in aos-spec/proc/kernel/costs/use/record).
import copy, json, secrets, threading

import aos_use as U
import aos_userec
from agentbase import log

NOTE_UNKNOWN = '{} calls without usage'      # the note of a sum that lacks some
EXTRA = ('cache_read', 'cache_write', 'fresh')      # "Five extra usage keys" in aos-spec/agent/tokens: added up in total too, when a usage has them


def whole(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def extra_text(u, more):
    """The numbers after in and out on a line of X/agent tokens ("tokens" in aos-spec/agent/tokens), only those known, each a TAB field:
    "cache read R write W", "fresh F", then (last only) "turns N", "ctx N" (a "calls" in a last from before is not
    printed: it was the count of the CLI's iterations, which is always 1)."""
    c = ' '.join(f'{n} {u[k]}' for k, n in (('cache_read', 'read'), ('cache_write', 'write')) if whole(u.get(k)))
    f = (['cache ' + c] if c else []) + [f'{k} {u[k]}' for k in ('fresh',) + more if whole(u.get(k))]
    return ''.join('\t' + x for x in f)


def usage_of(reply):
    """The reply's "usage" ("agent reads usage" in aos-spec/agent/tokens) when it is an object whose in and out are whole numbers 0 or more (other keys
    such as "cached", turns, ctx are kept as they are; cache_read, cache_write, fresh are added up too); else
    None (taken as not given: not an error, not guessed)."""
    u = reply.get('usage') if isinstance(reply, dict) else None
    ok = lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0
    return u if isinstance(u, dict) and ok(u.get('in')) and ok(u.get('out')) else None


class UsageMixin:
    """usage: a mixin of agent.Agent."""

    use_n = use_done = 0      # snapshots taken; the newest tried (an older one is never written over it: two threads write)
    use_was = None            # (epoch, {what: spent}) of the newest one; None = not looked at the record yet
    use_said = ''             # why the record could not be written, as the log was told last
    use_lock = threading.Lock()      # one writer of use/self.json at a time (one agent per process)

    def use_lines2(self):
        """The record lines of this agent's own tokens (aos-spec/proc/kernel/costs/use): in and out spent. No call: 0; calls but
        none with usage: null; some without: what is known, lacks 1 and a note."""
        with self.cv:
            us = self.usage
            calls, known = us['calls'], us['known']
            res = []
            for what, k in ((U.WHAT_TOKENS_IN, 'in'), (U.WHAT_TOKENS_OUT, 'out')):
                v = {U.WHAT: what, U.UNIT: U.UNIT_TOKEN, U.SPENT: None if calls and not known else us[k]}
                if 0 < known < calls:
                    v[U.LACKS], v[U.NOTE] = 1, NOTE_UNKNOWN.format(calls - known)
                res.append(v)
        return res

    def use_write(self):
        """Write use/self.json from self.usage. A spent lower than the record's (or gone to null) gets a new epoch. Never
        raises: a write that fails is said in the log once, not at each call."""
        if not self.proc:
            return
        try:
            with self.cv:
                lines = self.use_lines2()
                self.use_n += 1
                n = self.use_n
            with self.use_lock:
                if n <= self.use_done:      # a newer state was written already
                    return
                self.use_done = n
                if self.use_was is None:
                    doc = aos_userec.read(self.proc).get(U.WRITER_SELF)
                    self.use_was = (doc[U.S_EPOCH], {v[U.WHAT]: v.get(U.SPENT) for v in doc[U.R_LINES]}) if doc else ('', {})
                epoch, was = self.use_was
                now = {v[U.WHAT]: v[U.SPENT] for v in lines}
                if not epoch or any(was.get(w) is not None and (s is None or s < was[w]) for w, s in now.items()):
                    epoch = secrets.token_hex(4)
                self.use_was = epoch, now
                why = aos_userec.write(self.proc, U.WRITER_SELF, lines, epoch)
                if why and why != self.use_said:
                    log('warning: ' + why)
                self.use_said = why
        except Exception as e:      # the record is beside the work: a round goes on whatever happens to it
            why = f'{U.USE_DIR}/{U.WRITER_SELF}{U.REC_SUFFIX} is not written: {e}'
            if why != self.use_said:
                log('warning: ' + why)
                self.use_said = why

    def llm_done(self, reply, sec, compact=False):
        """A model call that went through (exit 0, a readable reply): last (not for compact's call:
        "compact's usage" in aos-spec/agent/compact) and total; the event llm ("The llm event" in aos-spec/agent/tokens) {"agent", "sec"} (+ "usage" as it is when it has one;
        + "compact": true for compact's call)."""
        u = usage_of(reply)
        with self.cv:
            us = self.usage
            us['calls'] += 1
            if u is not None:
                us['known'] += 1
                us['in'] += u['in']
                us['out'] += u['out']
                for k in EXTRA:      # only when given; a save.json from before has none of these keys
                    if whole(u.get(k)):
                        us[k] = us.get(k, 0) + u[k]
            if not compact:
                us['last'] = copy.deepcopy(u)
        self.use_write()
        self.fire('llm', {'sec': sec, **({'usage': u} if u is not None else {}), **({'compact': True} if compact else {})})

    def tokens(self, as_json):
        """X agent tokens ("tokens" in aos-spec/agent/tokens)."""
        with self.cv:
            us = copy.deepcopy(self.usage)
        last, k = us['last'], us['known']
        total = {'calls': us['calls'], 'known': k, 'in': us['in'], 'out': us['out'],
                 **{x: us[x] for x in EXTRA if whole(us.get(x))}}
        if as_json:
            return json.dumps({'last': last, 'total': total}, ensure_ascii=False) + '\n'
        s = 'last\t' + (f'{last["in"]}\t{last["out"]}' + extra_text(last, ('turns', 'ctx')) if last else '-\t-') + '\n'
        s += f'total\t{us["calls"]}\t' + (f'{us["in"]}\t{us["out"]}' + extra_text(total, ()) if k else '-\t-') + '\n'
        if us['calls'] > k:
            s += f'({us["calls"] - k} calls without usage)\n'
        return s
