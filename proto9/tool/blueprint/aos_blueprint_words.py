"""aos_blueprint_words: the words of proc() that set a tool up on it (start=, ask=): check the dict, make the setup words, run `setup` on a proc just started, compare one already there, read it back.

A word is one entry of WORDS. Its tool is $AOS_HOME/tool/base/<word>: `.exec setup X <settings>` makes the calls, and
`X agent tools get <word>` prints the settings as "argv", which is all that is compared and read back.
"""
import json
import os
import subprocess

import aos_blueprint_src as bsrc
from aos_blueprint import DUR_RE, NAME_RE, ROOT_LEVEL, Src, _fail, _path, expand, unexpand
from aos_blueprint_changed import CALL_TIMEOUT, NO_ANSWER, aos
import platproc


def _check_start(call, value):
    """start={'src': {name: path or src()}, 'max': int, 'idle': D}, every key optional -> a copy."""
    if not isinstance(value, dict) or set(value) - {'src', 'max', 'idle'}:
        _fail(call, f"start must be a dict with the keys src, max, idle (a helper that stays is a proc under procs=), got {value!r}")
    out = dict(value)
    if 'src' in out:
        if not isinstance(out['src'], dict):
            _fail(call, f"start['src'] must be a dict name -> source folder or src(), got {out['src']!r}")
        out['src'] = dict(out['src'])
        for name, s in out['src'].items():
            if not isinstance(name, str) or not NAME_RE.match(name):
                _fail(call, f"start['src']: {name!r} is not a name (letters, digits, _ - . ; not starting with - or .)")
            if not isinstance(s, Src):
                _path(call, f"start['src'][{name!r}]", s)
    if 'max' in out and (not isinstance(out['max'], int) or isinstance(out['max'], bool) or out['max'] < 1):
        _fail(call, f"start['max'] must be a whole number above 0, got {out['max']!r}")
    if 'idle' in out and not (isinstance(out['idle'], str) and DUR_RE.match(out['idle'])):
        _fail(call, f"start['idle'] must be a duration such as '15m' or '90s', got {out['idle']!r}")
    return out


def _start_argv(cfg, home, src_dir):
    out = []
    for name, s in cfg.get('src', {}).items():
        out += ['--src', f'{name}={bsrc.dest_of(s, src_dir) if isinstance(s, Src) else expand(s, home)}']
    for key in ('max', 'idle'):
        if key in cfg:
            out += [f'--{key}', str(cfg[key])]
    return out


def _start_back(argv, home):
    cfg = {}
    for flag, value in zip(argv[::2], argv[1::2]):
        if flag == '--src' and '=' in value:
            name, path = value.split('=', 1)
            cfg.setdefault('src', {})[name] = unexpand(path, home)
        elif flag == '--max' and value.isdigit():
            cfg['max'] = int(value)
        elif flag == '--idle':
            cfg['idle'] = value
        else:
            return None
    return None if len(argv) % 2 else cfg


def _start_missing(cfg, home):
    return [f'src {n}: {s} is not a folder' for n, s in cfg.get('src', {}).items()
            if not isinstance(s, Src) and not os.path.isdir(expand(s, home))]


def _check_ask(call, value):
    """ask={'book': absolute path or $AOS_HOME/..., 'owner': bool}, both optional -> a copy; owner False is left out."""
    if not isinstance(value, dict) or set(value) - {'book', 'owner'}:
        _fail(call, f'ask must be a dict with the keys book, owner, got {value!r}')
    out = dict(value)
    if 'book' in out:
        _path(call, "ask['book']", out['book'])
    if not isinstance(out.get('owner', False), bool):
        _fail(call, f"ask['owner'] must be True or False, got {out['owner']!r}")
    if not out.get('owner', True):
        del out['owner']
    return out


def _ask_argv(cfg, home, src_dir):
    book = ['--book', expand(cfg['book'], home)] if 'book' in cfg else []
    return book + (['--owner'] if cfg.get('owner') else [])


def _ask_back(argv, home):
    cfg, rest = {}, list(argv)
    while rest:
        flag = rest.pop(0)
        if flag == '--owner':
            cfg['owner'] = True
        elif flag == '--book' and rest:
            cfg['book'] = unexpand(rest.pop(0), home)
        else:
            return None
    return cfg


def _ask_missing(cfg, home):
    folder = os.path.dirname(expand(cfg.get('book', ''), home))
    return [f"book {cfg['book']}: the folder {folder} is not there, and nothing makes it"] \
        if folder and not os.path.isdir(folder) else []


# word -> check(call, value), argv(cfg, home, src_dir), back(argv, home), srcs(cfg), missing(cfg, home): why lines for
# paths that are not there; adds: what its setup and its tool put on an agent or take off it, as aos_blueprint_changed
# names them, which is therefore no change made by hand; ext: (level, name, True) its setup adds, or None
WORDS = {'start': {'check': _check_start, 'argv': _start_argv, 'back': _start_back,
                   'srcs': lambda cfg: [s for s in cfg.get('src', {}).values() if isinstance(s, Src)],
                   'missing': _start_missing,
                   'adds': {'tools': ('+start',), 'hooks': ('+new_mail/start_seen',), 'timers': ('+start_watch',)},
                   'ext': (ROOT_LEVEL, 'kernel', True)},
         'ask': {'check': _check_ask, 'argv': _ask_argv, 'back': _ask_back, 'srcs': lambda cfg: [], 'missing': _ask_missing,
                 'adds': {'tools': ('+ask', '-user_ask', '-user_notify'), 'hooks': ('+new_mail/ask_seen',)}, 'ext': None}}


def check(call, given):
    """given: {word: what proc() got, None when not given} -> {word: cfg} of those given."""
    return {w: WORDS[w]['check'](call, v) for w, v in given.items() if v is not None}


def srcs(p):
    """-> [Src] of proc p: its target and those its words name."""
    out = [p.target] if isinstance(p.target, Src) else []
    for w, cfg in p.words.items():
        out += WORDS[w]['srcs'](cfg)
    return out


def program(word, home):
    return os.path.join(os.path.realpath(home), 'tool', 'base', word, '.exec')


def setup_words(word, cfg, x, home, src_dir):
    """-> the program and its words that set the word up on the proc at x (no 'aos' in front)."""
    return [program(word, home), 'setup', x] + WORDS[word]['argv'](cfg, home, src_dir)


def setup(words, home):
    """Run one setup_words(). -> (exit code, what it printed)."""
    try:
        r = subprocess.run(platproc.argv_of(words[0], words[1:]), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=2 * CALL_TIMEOUT,
                           env=dict(os.environ, AOS_HOME=home))
    except subprocess.TimeoutExpired:
        return NO_ANSWER, f'no answer in {2 * CALL_TIMEOUT} s'
    except OSError as e:
        return 126, str(e)
    return r.returncode, (r.stdout + r.stderr).strip()


def on(home, x, word):
    """-> the words the tool of this word was added with on the agent x, or None when x has no such tool (one of the
    same name that is not it counts as none)."""
    rc, out = aos(home, ['req', x, 'agent', 'tools', 'get', word])
    if rc != 0:
        return None
    try:
        got = json.loads(out)
        with open(os.path.join(home, 'tool', 'base', word, 'tooldef.json'), encoding='utf-8') as f:
            mine = json.load(f)['inputSchema']
        return got.get('argv', []) if got.get('inputSchema') == mine else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def hide(c, word):
    """Take what the word's own setup adds out of c (aos_blueprint_changed.Changed)."""
    for kind, items in WORDS[word]['adds'].items():
        for item in items:
            if item in c.names.get(kind, []):
                c.names[kind].remove(item)
                if not c.names[kind]:
                    del c.names[kind]
    if WORDS[word]['ext'] in c.ext:
        c.ext.remove(WORDS[word]['ext'])


def differs(p, c, home, src_dir, x):
    """build, on a proc already there: -> a line for each word of p that is not as written; c loses what the words that
    are there added."""
    out = []
    for word, cfg in p.words.items():
        have, want = on(home, x, word), WORDS[word]['argv'](cfg, home, src_dir)
        if have is None:
            out.append(f'{word} is not on it; the blueprint sets it up only on a proc it starts')
            continue
        hide(c, word)
        if have != want:
            out.append(f'{word} is set up with {have}, the blueprint says {want}')
    return out


def read_back(home, x, c):
    """read: -> {word: cfg} of the words on the agent x; c loses what they added."""
    out = {}
    for word, spec in WORDS.items():
        argv = on(home, x, word)
        cfg = None if argv is None else spec['back'](argv, home)
        if cfg is not None:
            hide(c, word)
            out[word] = cfg
    return out


def helpers(k):
    """-> {proc id: (job, state)} of the helpers the agent at k started itself and will take away again (the records of
    the tool start, but for those of procs that were there before)."""
    try:
        with open(os.path.join(k, 'agent', 'start', 'jobs.json'), encoding='utf-8') as f:
            return {n: (r['job'], r['state']) for n, r in json.load(f).items() if not r['standing']}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
