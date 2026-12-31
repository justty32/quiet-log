# aos_use.py: kernel.use -- every name of it (v1 and v2), one snapshot line of each, and the words "readings" takes.
import json
from datetime import datetime, timezone

from aos_args import UsageError

# ----- names a person or an agent types or reads: all of them here, the code uses the constant -----
# the formats, the word that asks, the key in X/meta.json that lists the live formats X's root answers
FORMAT = 'kernel.use/v1'
FORMAT2 = 'kernel.use/v2'
READINGS = 'readings'
KEY = 'interfaces'
VIA = 'via'                  # in an entry of that list: the word at the root that answers its format

# the flags and the values of --by
FLAG_WHAT, FLAG_BY, FLAG_T = '--what', '--by', '-t'
BY_TOTAL, BY_CHILD, BY_PROC = 'total', 'child', 'proc'
BYS = (BY_TOTAL, BY_CHILD, BY_PROC)

# the keys of a snapshot line and of a record; a record has S_EPOCH, S_AT and R_LINES
S_FORMAT, S_SERIES, S_EPOCH, S_AT, S_VALUE = 'format', 'series', 'epoch', 'at', 'value'
R_LINES = 'lines'

# the fields of a value
KERNEL, WHO, WHAT, UNIT, PART = 'kernel', 'who', 'what', 'unit', 'part'
USED, SPENT, MAX, LACKS, SILENT = 'used', 'spent', 'max', 'lacks', 'silent'
SAYS, STATE, SINCE, NOTE, SUM = 'says', 'state', 'since', 'note', 'sum'
NUMBERS = (USED, SPENT, MAX)

# the values of part and of sum
PART_OWN, PART_BELOW, PART_GONE = 'own', 'below', 'gone'
PARTS = (PART_OWN, PART_BELOW, PART_GONE)
SUM_WHO, SUM_HELD, SUM_SAME = 'who', 'held', 'same'
SUMS = (SUM_WHO, SUM_HELD, SUM_SAME)

# the values of state: why a number is missing (a hole), of a proc line, of a caller's line
NO_ANSWER, BAD_ANSWER, NOT_OFFERED, NOT_ASKED = 'no answer', 'bad answer', 'not offered', 'not asked'
HOLE_STATES = (NO_ANSWER, BAD_ANSWER, NOT_OFFERED, NOT_ASKED)
RUNNING, STOPPED, SLEEPING, ADDED = 'running', 'stopped', 'sleeping', 'added'
HELD, ORPHAN, WAITING = 'held', 'orphan', 'waiting'

# the words of what, and the units
WHAT_PROC, WHAT_CPU, WHAT_MEM = 'proc', 'cpu', 'mem'
WHAT_TOKENS = 'tokens'
WHAT_TOKENS_IN, WHAT_TOKENS_OUT = 'tokens in', 'tokens out'
WHAT_SERVED_IN, WHAT_SERVED_OUT = 'tokens served in', 'tokens served out'
WHAT_ATTENTION_CHARS, WHAT_ATTENTION_ASKS = 'attention chars', 'attention asks'
WHAT_QUOTA, WHAT_SLOT, WHAT_CALL = 'quota', 'slot', 'call'
MEASURED = (WHAT_PROC, WHAT_CPU, WHAT_MEM)                    # believed only from a kernel that measures them
PER_ASKER = (WHAT_ATTENTION_CHARS, WHAT_ATTENTION_ASKS)       # their lines keep the asker as who
UNIT_TOKEN, UNIT_USEC, UNIT_BYTES, UNIT_PERCENT = 'token', 'usec', 'B', '%'

# the setting in X/kernel/conf.json and its values
USE_SILENT = 'use_silent'
SILENT_EMPTY, SILENT_STOP = 'empty', 'stop'

# files and folders: X/use/<writer>.json; X/kernel/conf.json and X/kernel/use.json
USE_DIR = 'use'
REC_SUFFIX = '.json'
WRITER_SELF, WRITER_BELOW = 'self', 'below'
WRITER_QUOTA, WRITER_OWN_TURNS = 'quota', 'own-turns'
KERNEL_DIR = 'kernel'
CONF_FILE = 'conf.json'
GONE_FILE = 'use.json'

USAGE = f'{READINGS} {FORMAT} [{FLAG_T} <seconds>]'
USAGE2 = f'{READINGS} {FORMAT2} [{FLAG_WHAT} <word>]... [{FLAG_BY} {"|".join(BYS)}] [{FLAG_T} <seconds>]'
T_DEFAULT, T_MAX = 1.0, 60      # seconds of -t


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def line(epoch, kernel, who, what, *apart, **value):
    """One snapshot of FORMAT as a JSON line. apart: what else tells two lines of one kernel, who and what apart."""
    return json.dumps({S_FORMAT: FORMAT, S_SERIES: json.dumps([kernel, who, what, *apart]), S_EPOCH: epoch, S_AT: _now(),
                       S_VALUE: {KERNEL: kernel, WHO: who, WHAT: what, **value}}, ensure_ascii=False) + '\n'


def is_hole(value):
    """Is the value of a FORMAT2 line a hole: a state that says why, and no number or words."""
    return value.get(STATE) in HOLE_STATES and not any(k in value for k in (*NUMBERS, SAYS))


def line2(epoch, at, value):
    """One snapshot of FORMAT2 as a JSON line; at None: now. The series is made from what tells two lines apart."""
    series = [value.get(k) for k in (KERNEL, WHO, WHAT, UNIT, PART, SUM)] + [value[STATE] if is_hole(value) else None]
    return json.dumps({S_FORMAT: FORMAT2, S_SERIES: json.dumps(series), S_EPOCH: epoch, S_AT: at or _now(), S_VALUE: value},
                      ensure_ascii=False) + '\n'


def _seconds(text):
    """The seconds a -t names, or -1 when it names none."""
    try:
        return float(text)
    except ValueError:
        return -1.0


def timeout(argv):
    """The words after "readings" -> the seconds of -t (1 without it), or UsageError naming what is offered."""
    t = T_DEFAULT
    if len(argv) == 3 and argv[1] == FLAG_T:
        t = _seconds(argv[2])
    if argv[:1] != [FORMAT] or len(argv) not in (1, 3) or (len(argv) == 3 and argv[1] != FLAG_T) or not 0 <= t <= T_MAX:
        raise UsageError(f'{READINGS}: usage: {USAGE}')
    return t


def _word_ok(w):
    """Can w be a --what: not empty, one line, and text (it can be written as UTF-8)."""
    try:
        w.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return w.splitlines() == [w]


def question(argv):
    """The words after "readings" for FORMAT2 -> (what: list of str, by, t: float); UsageError with the usage line."""
    bad = UsageError(f'{READINGS}: usage: {USAGE2}')
    if argv[:1] != [FORMAT2] or len(argv) % 2 != 1:      # every flag has one value
        raise bad
    what, by, t = [], None, None
    for flag, v in zip(argv[1::2], argv[2::2]):
        if flag == FLAG_WHAT and _word_ok(v):
            what.append(v)
        elif flag == FLAG_BY and by is None and v in BYS:
            by = v
        elif flag == FLAG_T and t is None and 0 <= _seconds(v) <= T_MAX:
            t = _seconds(v)
        else:
            raise bad
    return what, by or BY_CHILD, T_DEFAULT if t is None else t
