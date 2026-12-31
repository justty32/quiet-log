# resbase.py: what the modules of a resource kernel and res-run share -- names, exit codes, flags, amounts, and say().
import re

from aos_args import CALLER_RULE, UsageError, caller_why

DOMAIN = 'res'                 # the domain word: R/res/, "R res ..."
OK, NOT_NOW, BAD, BLOCKED = 0, 1, 2, 5      # done; not now; a bad call; more than there is, or dropped
HELD, WAITING = 'held', 'waiting'
KINDS, NOW = 'kinds.json', 'now.json'       # in R/res/: what is declared (kept); how it is now (read by anyone)
STOP_WAIT = 3.0                # seconds a stop waits for the open requests to close
NAME_MAX, TEXT_MAX = 64, 200
INT_RE = re.compile(r'^-?\d+$')
PLACE_RE = re.compile(r'^place ([1-9]\d*) ([0-9a-f]{16})$')      # what take answers when the place is given


def say(out, rc, text):
    if text:
        out.write(text if text.endswith('\n') else text + '\n')
    return rc


def bad(what, why):
    return UsageError(f'{DOMAIN} {what}: {why} (nothing done)')


def parse(argv, what, flags, named=False):
    """flags: {"--x": True when it takes a value}, given as --x <v> or --x=<v>; after "--" all are words. named: --from
    must be there. -> (words, {flag: value or True})."""
    words, got, i = [], {}, 0
    while i < len(argv):
        a = argv[i]
        i += 1
        if a == '--':
            words += argv[i:]
            break
        if not a.startswith('-') or INT_RE.match(a):
            words.append(a)
            continue
        name, eq, value = a.partition('=')
        if name not in flags or name in got:
            raise bad(what, f'unknown flag "{a}"' if name not in flags else f'{name} is given twice')
        if not flags[name]:
            if eq:
                raise bad(what, f'{name} takes no value')
            got[name] = True
            continue
        if not eq:
            if i >= len(argv):
                raise bad(what, f'{name} needs a value')
            value = argv[i]
            i += 1
        got[name] = value
    if '--from' in flags:
        if named and '--from' not in got:
            raise bad(what, 'say who asks: --from <name>')
        why = caller_why(got.setdefault('--from', '-'))
        if why:
            raise bad(what, f'--from is {CALLER_RULE}: {why}')
    return words, got


def whole(w, what, name, least=0):
    """A whole number word -> int."""
    if not (w.isascii() and w.isdigit() and len(w) <= 15 and int(w) >= least):
        raise bad(what, f'{name} is a whole number from {least} up, not "{w[:40]}"')
    return int(w)


def text(w, what, name, most=TEXT_MAX):
    """One line of text that can be written down."""
    try:
        w.encode('utf-8')
    except UnicodeEncodeError:
        w = ''
    if w.splitlines() != [w] or '\t' in w or len(w) > most:
        raise bad(what, f'{name} is one line of 1 to {most} characters, without a tab')
    return w


def kind_name(w, what):
    w = text(w, what, '<name>', NAME_MAX)
    if '=' in w or w.startswith('-') or w != w.strip():
        raise bad(what, '<name> has no "=", does not begin with "-" and has no space around it')
    return w
