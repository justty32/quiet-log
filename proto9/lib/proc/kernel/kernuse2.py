# kernuse2.py: "X readings kernel.use/v2" (aos-spec/proc/kernel/costs/use): Answer, a proc with nobody below; Use2, a process kernel.
# The one way own lines, holes and epochs are made, used by kernels, agents and proclib.Proc. The lines take their shape in
# aos_usefold. A child is asked live, else told from its record in use/. A kernel keeps use/below.json, what it told of those below.
import json
import os
import secrets
import threading

import aos_lib as L
import aos_use as U
import aos_usefold
import aos_userec
import kerngone
import kernuse

EXEC = 'exec'      # the registry's kind of a proc the kernel started
# the fields of a value that a line of below.json keeps
KEPT = (U.WHAT, U.UNIT, U.USED, U.SPENT, U.MAX, U.SAYS, U.NOTE, U.PART, U.LACKS, U.SILENT, U.STATE, U.SUM)


def token_lines(spent):
    """The own record lines of a program that counts no model call of its own: tokens in and out; spent None: not measured."""
    return [{U.WHAT: w, U.UNIT: U.UNIT_TOKEN, U.SPENT: spent} for w in (U.WHAT_TOKENS_IN, U.WHAT_TOKENS_OUT)]


def pick(argv, v1, v2, out):
    """The words after "readings", by the format they begin with: v1(argv, out) or v2(argv, out)."""
    if argv[:1] == [U.FORMAT]:
        return v1(argv, out)
    if argv[:1] == [U.FORMAT2]:
        return v2(argv, out)
    raise L.UsageError(f'{U.READINGS}: usage: {U.USAGE2} | {U.USAGE}')


def _line(kernel, who, v, at=None, epoch=None):
    """A line of aos_usefold from the fields of a record line: kernel and who set by the reader, part own unless it says."""
    return {U.S_AT: at, U.S_EPOCH: epoch, U.S_VALUE: {U.PART: U.PART_OWN, **v, U.KERNEL: kernel, U.WHO: who}}


def _asked(lines, asked):
    """Of a record's lines those that answer the asked words. A hole with what None (nothing asked then) is told as each
    asked word, unless a hole of that part and state for that word is there already."""
    if not asked:
        return lines
    res = [x for x in lines if aos_usefold.match(x[U.S_VALUE].get(U.WHAT), asked)]
    named = [x[U.S_VALUE] for x in res if U.is_hole(x[U.S_VALUE])]
    for x in lines:
        v = x[U.S_VALUE]
        if v.get(U.WHAT) is not None or not U.is_hole(v):
            continue
        for w in dict.fromkeys(asked):
            if not any(n[U.PART] == v[U.PART] and n[U.STATE] == v[U.STATE]
                       and (aos_usefold.match(n[U.WHAT], [w]) or aos_usefold.match(w, [n[U.WHAT]])) for n in named):
                res.append({**x, U.S_VALUE: {**v, U.WHAT: w}})
    return res


def _mark(line, why):
    """A record line of a proc that was not answered live: why as its state; one that lists the format counts in lacks."""
    v = line[U.S_VALUE]
    if U.is_hole(v) or why not in U.HOLE_STATES and v.get(U.STATE) in U.HOLE_STATES:
        return line
    v = {**v, U.STATE: why}
    if why in U.HOLE_STATES:
        v[U.LACKS] = max(v.get(U.LACKS, 0), 1)
    return {**line, U.S_VALUE: v}


def _reply2(root, text):
    """The reply of the proc at root -> (its lines for aos_usefold, False); ValueError when one of them is not allowed."""
    checked, _ = kernuse._reply(root, text, U.FORMAT2)
    res = []
    for s in checked:
        d = json.loads(s)
        at, epoch, v = d.get(U.S_AT), d.get(U.S_EPOCH), d[U.S_VALUE]
        rest = {k: x for k, x in v.items() if k not in (U.KERNEL, U.WHO, U.PART, U.SINCE)}
        who = v.get(U.WHO)
        if not (U.WHO in v and (who is None or aos_userec._text(who)) and aos_userec._text(v[U.KERNEL])
                and v.get(U.PART, U.PART_OWN) in U.PARTS and aos_userec._number(v.get(U.SINCE))
                and aos_userec._text(epoch) and epoch and isinstance(at, str) and aos_userec.AT.fullmatch(at)):
            raise ValueError('not a line of this format')
        why = aos_userec._line_why(rest, True)      # the field checks of a record line
        if why:
            raise ValueError(why)
        res.append({U.S_AT: at, U.S_EPOCH: epoch, U.S_VALUE: v})
    return res, False


def _spent(lines):
    """Record lines -> the spent of each thing in them."""
    res = {}
    for v in lines:
        if v.get(U.SPENT) is not None:
            key = v[U.WHAT], v.get(U.UNIT), v.get(U.PART), v.get(U.SUM)
            res[key] = max(res.get(key, 0), v[U.SPENT])
    return res


class Answer:
    """The answer of the proc at root with nobody below. own(): -> (the epoch of its own lines or None, its record lines)."""

    def __init__(self, root, own):
        self.root, self.own = root, own
        self.token, self.falls = secrets.token_hex(4), 0      # falls: new epochs given, for a fall or a reset below
        self.lock = threading.Lock()      # of told and falls; never held while asking or writing
        self.told = {}      # (--by, what a line is about) -> (epoch, the spent last told, its aos_usefold.FROM then)

    def write_self(self, log):
        """use/self.json from own(), as every program of aos writes it."""
        epoch, lines = self.own()
        why = aos_userec.write(self.root, U.WRITER_SELF, lines, epoch or self.token)
        if why:
            log('warning: ' + why)

    def own_lines(self, asked):
        """Its own lines and those of the records other writers keep in its use/, with a hole for each word none answers."""
        epoch, lines = self.own()
        me = self.root
        res = [_line(me, me, v, epoch=epoch) for v in lines]
        for writer, doc in aos_userec.read(me).items():
            if writer not in (U.WRITER_SELF, U.WRITER_BELOW):
                res += [_line(me, me, v, doc[U.S_AT], doc[U.S_EPOCH]) for v in doc[U.R_LINES]]
        res = _asked(res, asked)
        return res + aos_usefold.holes(me, me, res, asked)

    def mark(self):
        """Taken before the procs below are listed, for gone()."""
        return 0

    def gone(self, asked, kids, mark):
        """What procs no longer there spent: a proc with nobody below keeps none."""
        return []

    def children(self, asked, by, t):
        """Ask what is below -> a call that gives {root: its lines}."""
        return dict

    def _epoch(self, by, x):
        """The epoch of a line that has none: a new one when the spent told for this series fell, or a source that went into
        it was reset. One series can mean another sum in another --by (gone of X), so each --by has epochs of its own."""
        v = x[U.S_VALUE]
        key = (by, *(v.get(k) for k in (U.KERNEL, U.WHO, U.WHAT, U.UNIT, U.PART)))
        with self.lock:
            epoch, last, was = self.told.get(key, (f'{self.token}.{by}', None, {}))
            spent = v.get(U.SPENT)
            if spent is not None and v.get(U.SUM) is None:
                now = x.get(aos_usefold.FROM, {})
                if last is not None and (spent < last or aos_usefold.lost(was, now)):
                    self.falls += 1
                    epoch = f'{self.token}.{by}.{self.falls}'
                self.told[key] = epoch, spent, now
        return epoch

    def answered(self, asked, by, gone, kids):
        """Called after an answer went out."""

    def readings(self, argv, out):
        """argv: the words after "readings", the first is FORMAT2."""
        asked, by, t = U.question(argv)
        mark = self.mark()
        got = self.children(asked, by, t)      # asked first: we look while they answer
        own = self.own_lines(asked)
        kids = got()
        gone = self.gone(asked, kids, mark)      # after their records are read: what left meanwhile is told once
        res = aos_usefold.shape(self.root, own, gone, kids, by)
        out.write(''.join(U.line2(x[U.S_EPOCH] or self._epoch(by, x), x[U.S_AT], x[U.S_VALUE]) for x in res))
        self.answered(asked, by, gone, kids)
        return 0


class Use2(Answer):
    """One per process kernel k (K = k.K). own: as Answer's; None: a plain kernel, which writes its self.json here."""

    def __init__(self, k, own=None):
        super().__init__(k.K, own or (lambda: (None, token_lines(0))))
        self.k = k
        self.wlock = threading.Lock()      # one writer of below.json at a time
        self.kept = {}      # (part, what, unit) of a line of below.json -> its aos_usefold.FROM when last kept
        if own is None:
            self.write_self(k.log)

    def mark(self):
        return kerngone.of(self.k).mark()

    def gone(self, asked, kids, mark):
        """From K/kernel/use.json (kerngone); a proc counted there is taken out of kids."""
        lines, left = kerngone.of(self.k).look(mark)
        for i in left:
            root = os.path.join(self.k.pdir, i)
            if not os.path.lexists(root):      # one there now is a new proc with that id
                kids.pop(root, None)
        me = self.root
        return _asked([_line(me, me, {**v, U.PART: U.PART_GONE}) for v in lines], asked)

    def children(self, asked, by, t, live=True):
        """Running procs that list FORMAT2 are asked at once; got() tells the others, and those without a whole good
        reply, from their records. live False: nobody is asked."""
        todo, ask = [], []
        for i, e in sorted((i, dict(e)) for i, e in list(self.k.procs.items())):      # no kernel lock, as in kernuse
            root = os.path.join(self.k.pdir, i)
            if e['kind'] != EXEC:
                todo.append((root, True, None))
                continue
            status = e.get('status')
            todo.append((root, False, status if status in (U.STOPPED, U.SLEEPING) else None))
            if live and status == U.RUNNING and kernuse._listed(root, U.FORMAT2)[0]:
                ask.append(root)
        words = [x for w in asked for x in (U.FLAG_WHAT, w)] + [U.FLAG_BY, U.BY_PROC if by == U.BY_PROC else U.BY_TOTAL]
        asking = kernuse.Asked(ask, t, U.FORMAT2, words, _reply2) if ask else None

        def got():
            answers = asking.got() if asking else {}
            res = {}
            for root, added, why in todo:
                if added:      # not asked, not summed
                    res[root] = [_line(self.root, root, {U.WHAT: None, U.STATE: U.ADDED})]
                    continue
                lines, _, hole = answers.get(root, (None, False, None))
                if root in answers and not hole:
                    res[root] = lines or aos_usefold.holes(root, root, [], asked)
                else:
                    res[root] = self._record(root, asked, hole[0] if hole else why)
            return res
        return got

    def _record(self, root, asked, why):
        """The child at root from its record. why: None, or the state its lines get."""
        me = self.root
        lines = [_line(me, root, v, doc[U.S_AT], doc[U.S_EPOCH])
                 for doc in aos_userec.read(root).values() for v in doc[U.R_LINES]]
        lines = _asked(lines, asked)
        if why:
            lines = [_mark(x, why) for x in lines]
        miss = aos_usefold.holes(me, root, [x for x in lines if x[U.S_VALUE][U.PART] == U.PART_OWN], asked)
        if why in U.HOLE_STATES:
            miss = [{**x, U.S_VALUE: {**x[U.S_VALUE], U.STATE: why}} for x in miss]
        return lines + miss

    def answered(self, asked, by, gone, kids):
        if by != U.BY_PROC and not self.k.closed:      # once it stops, closing() writes the last word
            try:
                self._keep(asked, gone, kids)
            except Exception as e:      # the record is beside the answer
                self.k.log(f'warning: {U.USE_DIR}/{U.WRITER_BELOW}{U.REC_SUFFIX} is not written: {e}')

    def closing(self):
        """At the end of the kernel's shutdown: below.json from the records its children left. Never raises."""
        try:
            mark = self.mark()
            kids = self.children([], U.BY_TOTAL, 0, live=False)()
            self._keep([], self.gone([], kids, mark), kids)
        except Exception as e:
            self.k.log(f'warning: {U.USE_DIR}/{U.WRITER_BELOW}{U.REC_SUFFIX} is not written: {e}')

    def _keep(self, asked, gone, kids):
        """Write use/below.json when what is below changed or was reset; lines of words not asked stay as they were."""
        fresh, into = [], {}
        for x in aos_usefold.shape(self.root, [], gone, kids, U.BY_TOTAL):
            v = {k: x[U.S_VALUE][k] for k in KEPT if k in x[U.S_VALUE]}
            if v.get(U.PART) != U.PART_GONE:
                v[U.PART] = U.PART_BELOW
            if v[U.WHAT] not in U.MEASURED:      # a record is never believed about these
                fresh.append(v)
                if v.get(U.SPENT) is not None and U.SUM not in v:
                    into[v[U.PART], v[U.WHAT], v.get(U.UNIT)] = x.get(aos_usefold.FROM, {})
        with self.wlock:
            doc = aos_userec.read(self.root).get(U.WRITER_BELOW)
            old = doc[U.R_LINES] if doc else []
            if asked:      # an old hole for a word an asked one is under goes too: its silent is told anew
                fresh = [v for v in old if not (aos_usefold.match(v[U.WHAT], asked) or U.is_hole(v) and v[U.WHAT] is not None
                                                 and any(aos_usefold.match(w, [v[U.WHAT]]) for w in asked))] + fresh

            def canon(lines):
                return sorted(json.dumps(v, sort_keys=True) for v in lines)
            reset = any(aos_usefold.lost(self.kept.get(key, {}), now) for key, now in into.items())
            if canon(fresh) == canon(old) and not reset:
                self.kept.update(into)
                return
            now = _spent(fresh)
            fell = any(now.get(k, -1) < s for k, s in _spent(old).items())
            epoch = doc[U.S_EPOCH] if doc and not (fell or reset) else secrets.token_hex(4)
            why = aos_userec.write(self.root, U.WRITER_BELOW, fresh, epoch)
            if why:
                self.k.log('warning: ' + why)
            else:
                self.kept.update(into)
