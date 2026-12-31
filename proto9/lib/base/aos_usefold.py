# aos_usefold.py: how the lines of a kernel.use/v2 answer match, fold and take their shape ("Folding" in aos-spec/proc/kernel/costs/use); no I/O, no clock.
# A line here is {"at": str or None (now), "epoch": str or None, "value": {...}}; aos_use.line2 makes it text. Nothing given is changed.
# A folded line has epoch None: whether a folded sum fell or a part of it was reset is known only to who keeps the last one, so the
# caller sets it. For that such a line carries FROM beside at, epoch and value, never printed: {source: the set of its epochs}.
import os

import aos_use as U
import platpath

WORDS_MAX = 500      # characters of the joined "says" of a folded line
FROM = 'from'        # the key of a folded line's counting histories; a source is (kernel, who, part, what, unit) with a spent


def match(what, asked):
    """Does a line with this what answer the asked words: nothing asked, or what equals one or has it as first word."""
    if not asked:
        return True
    return what is not None and any(what == w or what.split()[:1] == [w] for w in asked)


def holes(kernel, who, lines, asked):
    """lines: what the proc itself gave (its reply or its records). -> a "not offered" line for each asked word none of them
    answers; nothing asked and no line: one with what None. kernel, who: of the new lines; part own."""
    if asked:
        missing = [w for w in dict.fromkeys(asked) if not any(match(x[U.S_VALUE].get(U.WHAT), [w]) for x in lines)]
    else:
        missing = [] if lines else [None]
    return [{U.S_AT: None, U.S_EPOCH: None,
             U.S_VALUE: {U.KERNEL: kernel, U.WHO: who, U.WHAT: w, U.PART: U.PART_OWN, U.STATE: U.NOT_OFFERED}} for w in missing]


def _apart(line):
    """Is the line never folded: a proc line, the line of an added proc, or one with sum."""
    v = line[U.S_VALUE]
    return v.get(U.WHAT) == U.WHAT_PROC or v.get(U.STATE) == U.ADDED or v.get(U.SUM) is not None


def _when(at):
    """An "at" as a key that sorts by time; None (now) is the newest."""
    if at is None:
        return 1, '', ''
    head, _, tail = at.rstrip('Z').partition('.')
    return 0, head, tail.ljust(9, '0')


def _newest(lines):
    """lines with, of those with sum "same" and one what and unit, only the newest."""
    best = {}
    for x in lines:
        v = x[U.S_VALUE]
        if v.get(U.SUM) == U.SUM_SAME:
            key = v.get(U.WHAT), v.get(U.UNIT)
            if key not in best or _when(x[U.S_AT]) > _when(best[key][U.S_AT]):
                best[key] = x
    keep = {id(x) for x in best.values()}
    return [x for x in lines if x[U.S_VALUE].get(U.SUM) != U.SUM_SAME or id(x) in keep]


def _group(line, kernel, who):
    """-> what two lines must share to become one: (is a hole, kernel, who, what, unit or state)."""
    v = line[U.S_VALUE]
    # lines per asker stay under their asker until the kernel above gives them the who it folds for
    if v.get(U.WHAT) in U.PER_ASKER and v.get(U.WHO) not in (None, who):
        kernel, who = v.get(U.KERNEL), v[U.WHO]
    hole = U.is_hole(v)
    return hole, kernel, who, v.get(U.WHAT), v.get(U.STATE) if hole else v.get(U.UNIT)


def _words(values):
    """The "says" of values, each as "<id>: <words>", up to WORDS_MAX characters; '' when there are none."""
    out = []
    for v in values:
        s = v.get(U.SAYS)
        if s is None:
            continue
        i = os.path.basename((v.get(U.WHO) or '').rstrip(platpath.SEPS))
        # words that begin with the id have it from a fold below
        out.append(s if not i or s.startswith(i + ': ') else f'{i}: {s}')
    return '; '.join(out)[:WORDS_MAX]


def _lacks(v):
    """How many procs a number line stands for that gave no number, or an incomplete one."""
    if U.LACKS in v:
        return v[U.LACKS]
    unknown = any(k in v and v[k] is None for k in (U.USED, U.SPENT))
    return 1 if unknown or v.get(U.STATE) in U.HOLE_STATES else 0


def _from(lines):
    """The counting histories that go into lines: of one folded before its FROM, of another its own source and epoch."""
    res = {}
    for x in lines:
        if FROM in x:
            for source, epochs in x[FROM].items():
                res.setdefault(source, set()).update(epochs)
            continue
        v = x[U.S_VALUE]
        if v.get(U.SPENT) is None:
            continue
        source = v.get(U.KERNEL), v.get(U.WHO), v.get(U.PART, U.PART_OWN), v.get(U.WHAT), v.get(U.UNIT)
        epochs = res.setdefault(source, set())
        if x[U.S_EPOCH] is not None:
            epochs.add(x[U.S_EPOCH])
    return res


def lost(was, now):
    """Was a source that is in both FROM mappings reset: has it lost an epoch it had. A new or a missing source is no reset."""
    return any(was[source] - now[source] for source in was.keys() & now.keys())


def _one(group, lines, part):
    """The lines of one group -> the one folded line."""
    hole, kernel, who, what, other = group
    values = [x[U.S_VALUE] for x in lines]
    v = {U.KERNEL: kernel, U.WHO: who, U.WHAT: what, U.PART: part}
    if hole:
        count = U.SILENT if other == U.NOT_OFFERED else U.LACKS
        v[U.STATE] = other
        v[count] = sum(x.get(count, 1) for x in values)
    else:
        if other is not None:
            v[U.UNIT] = other
        for k in (U.USED, U.SPENT):
            if any(k in x for x in values):
                known = [x[k] for x in values if x.get(k) is not None]
                v[k] = sum(known) if known else None
        lacks = sum(_lacks(x) for x in values)
        if lacks:
            v[U.LACKS] = lacks
        says = _words(values)
        if says:
            v[U.SAYS] = says
    ats = [x[U.S_AT] for x in lines]
    return {U.S_AT: None if None in ats else max(ats, key=_when), U.S_EPOCH: None, U.S_VALUE: v, FROM: _from(lines)}


def _groups(lines, kernel, who):
    out = {}
    for x in lines:
        out.setdefault(_group(x, kernel, who), []).append(x)
    return out


def fold(lines, kernel, who, part):
    """-> the lines of one part: all of lines that may be added, folded per what and unit (holes per what and state) under
    kernel, who and part, whatever part they came with; then those never folded (proc, added, sum) as they are."""
    add = [x for x in lines if not _apart(x)]
    return [_one(g, xs, part) for g, xs in _groups(add, kernel, who).items()] + _newest([x for x in lines if _apart(x)])


def _part(line):
    return line[U.S_VALUE].get(U.PART, U.PART_OWN)


def _of_child(root, kernel, lines):
    """A child's lines without the proc line it wrote of itself: the kernel above writes that one."""
    return [x for x in lines if not (x[U.S_VALUE].get(U.WHAT) == U.WHAT_PROC and x[U.S_VALUE].get(U.WHO) == root
                                     and x[U.S_VALUE].get(U.KERNEL) != kernel)]


def _each(kernel, lines):
    """The lines of --by proc: as they are; only the lines of several writers for one what of one proc become one."""
    by = {}
    for x in lines:
        v = x[U.S_VALUE]
        if not _apart(x) and U.PART not in v:
            x = {**x, U.S_VALUE: {**v, U.PART: U.PART_OWN}}
            v = x[U.S_VALUE]
        key = None if _apart(x) else (_group(x, v.get(U.KERNEL, kernel), v.get(U.WHO)), v[U.PART])
        by.setdefault(key if key else (id(x),), []).append(x)
    return _newest([xs[0] if len(xs) == 1 else _one(key[0], xs, key[1]) for key, xs in by.items()])


def shape(kernel, own, gone, children, by):
    """-> the lines of the answer of the kernel at kernel. own, gone: its own lines. children: {root: all lines of that
    direct child, with the proc line (and cpu, mem) this kernel writes of it}, in total shape for by total and child,
    every proc's for by proc."""
    below = {root: _of_child(root, kernel, lines) for root, lines in children.items()}
    gone = [x if _apart(x) else {**x, U.S_VALUE: {**x[U.S_VALUE], U.PART: U.PART_GONE}} for x in gone]
    all_below = [x for lines in below.values() for x in lines]
    if by == U.BY_PROC:
        return _each(kernel, own + gone + all_below)
    every = own + gone + all_below
    summed = _newest([x for x in every if x[U.S_VALUE].get(U.SUM) is not None])

    def add(lines, who, part, of=None):
        return fold([x for x in lines if not _apart(x) and (of is None or _part(x) in of)], kernel, who, part)

    def proc(x):
        return x[U.S_VALUE].get(U.WHAT) == U.WHAT_PROC

    if by == U.BY_TOTAL:
        res = [x for x in own if proc(x) and x[U.S_VALUE].get(U.WHO) == kernel]
        res += add(own, kernel, U.PART_OWN)
        res += add(all_below, kernel, U.PART_BELOW, (U.PART_OWN, U.PART_BELOW))
        res += add(gone + [x for x in all_below if _part(x) == U.PART_GONE], kernel, U.PART_GONE)
    else:
        res = [x for x in own if proc(x) or x[U.S_VALUE].get(U.STATE) == U.ADDED]
        res += add(own, kernel, U.PART_OWN) + add(gone, kernel, U.PART_GONE)
        for root, lines in below.items():
            res += [x for x in lines if x[U.S_VALUE].get(U.STATE) == U.ADDED
                    or proc(x) and x[U.S_VALUE].get(U.KERNEL) == kernel]
            for part in U.PARTS:
                res += add(lines, root, part, (part,))
    return res + summed
