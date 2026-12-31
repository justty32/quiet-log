# topscore.py: aos-top --live's records of how often a program or a model was right when it was tested, read from the score files a tester wrote.
"""records gives records as topuse.py describes them. A score file is a JSON list of {"what", "right", "of", "at" (UTC, optional), "who" (a root or a name,
optional)}. The newest row of a what and who counts, and a thing's own line adds up its whos. used is the rate in percent; the note says how many tries it
comes from, and between which two rates the real one lies by them (Wilson, 95%). A rate has no max, so it gets no bar and no colour."""
import math
import os

import aos_json
from topuse import ALL, epoch, record

ENDS = '.score.json'      # the files of a folder that are read
BIG = 1 << 20             # bytes: a longer file is no score file
MOST = 10 ** 12           # tries: more is no count
Z = 1.959964              # of the normal distribution, for 95%


def wilson(right, of):
    """-> (low, high), parts of 1: where the real rate lies, at 95%, when `right` of `of` tries were right (of > 0)."""
    p, zz = right / of, Z * Z
    middle, half = p + zz / (2 * of), Z * math.sqrt(p * (1 - p) / of + zz / (4 * of * of))
    return max(0.0, (middle - half) / (1 + zz / of)), min(1.0, (middle + half) / (1 + zz / of))


def said(right, of):
    """-> (the rate in percent, None when there is none; the note about it)."""
    if not of:
        return None, 'not measured'
    rate = 100 if right == of else 0 if right == 0 else max(1, min(99, round(100 * right / of)))      # 0% and 100% only when it is so
    low, high = wilson(right, of)
    return rate, f'{right} of {of}, really about {100 * low:.0f}-{100 * high:.0f}%'


def good(row):
    count = [row.get(k) for k in ('right', 'of')] if isinstance(row, dict) else [None]
    return all(type(n) is int for n in count) and 0 <= count[0] <= count[1] <= MOST and isinstance(row.get('what'), str) and row['what'].strip() != '' \
        and all(isinstance(row.get(k), (str, type(None))) for k in ('at', 'who'))


def load(path):
    """-> (the good rows of one file, what is wrong with it or '')"""
    name = os.path.basename(path)
    try:
        if not os.path.isfile(path):
            return [], f'{name}: no such file'
        with open(path, 'rb') as fh:
            got = fh.read(BIG + 1)
        rows = aos_json.loads(got.decode('utf-8')) if len(got) <= BIG else None
    except OSError as e:
        return [], f'{name}: {e.strerror}'
    except (ValueError, RecursionError):
        return [], f'{name}: not JSON'
    if not isinstance(rows, list):
        return [], f'{name}: not a list of scores'
    fine = [r for r in rows if good(r)]
    return fine, f'{name}: {len(rows) - len(fine)} of {len(rows)} rows are no score' if len(fine) < len(rows) else ''


def records(path):
    """The scores of a file, or of the files of a folder that end in ENDS; what cannot be read is one more record, whose note says why."""
    files = [path]
    if os.path.isdir(path):
        try:
            files = sorted(os.path.join(path, n) for n in os.listdir(path) if n.endswith(ENDS))
        except OSError:
            files = []
    newest, wrong = {}, [] if files else [f'{os.path.basename(path)}: no *{ENDS} in it']
    for f in files:
        rows, why = load(f)
        wrong += [why] if why else []
        for r in rows:
            whos, at = newest.setdefault(r['what'], {}), epoch(r.get('at') or '')
            who = r.get('who') or ALL
            if who not in whos or (at or 0) >= (whos[who][2] or 0):
                whos[who] = r['right'], r['of'], at
    out = []
    for what, whos in newest.items():
        total = whos.get(ALL) or [sum(n[k] for n in whos.values()) for k in (0, 1)]
        for who, n in {**whos, ALL: total}.items():
            rate, note = said(*n[:2])
            out.append(record('score', what, who, used=rate, unit='%', since=n[2] if who != ALL else None, note=note))
    if wrong:
        out.append(record('score', 'scores not read', ALL, unit='%', note=wrong[0] + (f' (and {len(wrong) - 1} more)' if len(wrong) > 1 else '')))
    return out
