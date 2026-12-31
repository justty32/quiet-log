# plat.py: which system this is and what it can do; the one module of this folder that asks; loads a backend only when asked.
import errno, os, sys, _thread

LINUX, NT = 'linux', 'nt'                  # platform names
UNIX, WINDOWS = 'unix', 'windows'          # path rules


def name():
    """The platform: "linux", "nt", or what python calls another system ("darwin")."""
    return NT if sys.platform == 'win32' else sys.platform


def rules():
    """Whose path rules hold here: UNIX or WINDOWS."""
    return WINDOWS if name() == NT else UNIX


# the sixteen capabilities; what is not one of them is base, and a platform's layer has it or is not a layer
HELD = 'held'
LINK_DIR, LINK_FILE, FIFO = 'link-dir', 'link-file', 'fifo'
CALLER = 'caller'
ASK_STOP, SH, TERMINAL = 'ask-stop', 'sh', 'terminal'
PROC_ENV = 'proc-env'
BOX_FILES, BOX_NET, BOX_PROCS, BOX_NESTED = 'box-files', 'box-net', 'box-procs', 'box-nested'
LIMIT_MEM, LIMIT_CPU = 'limit-mem', 'limit-cpu'
SCREEN = 'screen'

NAMES = {      # name -> (family, meaning as printed)
    HELD: ('hold', 'a folder held so that what was checked is what is used'),
    LINK_DIR: ('file', 'a link to a folder'),
    LINK_FILE: ('file', 'a link to a file'),
    FIFO: ('file', 'a named pipe as a file'),
    CALLER: ('chan', 'which process is at the other end of a connection'),
    ASK_STOP: ('proc', 'telling a process that takes no requests to stop'),
    PROC_ENV: ('view', 'reading a variable of another process of the same user'),
    SH: ('proc', 'a POSIX shell to run scripts'),
    TERMINAL: ('proc', 'a terminal that can be put in raw mode and drawn on'),
    BOX_FILES: ('box', 'a box that hides or write-protects files'),
    BOX_NET: ('box', 'a box without the network'),
    BOX_PROCS: ('box', 'a box that sees only its own processes'),
    BOX_NESTED: ('box', 'a box inside a box'),
    LIMIT_MEM: ('limit', 'a memory limit on a process tree'),
    LIMIT_CPU: ('limit', 'a CPU limit on a process tree'),
    SCREEN: ('screen', 'a terminal that stays and can be read and typed into'),
}

ROWS = {       # platform -> family -> the folder of its backend
    LINUX: {'file': 'posix', 'hold': 'posix', 'proc': 'posix', 'view': 'procfs', 'chan': 'unix',
            'box': 'bwrap', 'limit': 'cgroup', 'screen': 'tmux'},
    NT: {'file': 'win', 'hold': 'win', 'proc': 'win', 'view': 'win', 'chan': 'win',
         'box': 'win', 'limit': 'win', 'screen': 'psmux'},
}
BASE = ('file', 'hold', 'proc', 'view', 'chan')      # the families every platform must have
FAMILIES = BASE + ('box', 'limit', 'screen')
NOT_BUILT = 'not built yet'

HERE = os.path.dirname(os.path.realpath(__file__))  # where the backend folders are
_NONE_PY = os.path.join(HERE, 'none.py')
_loaded = {}                                        # file -> module
_none = {}                                          # (family, why) -> the none backend
_lock = _thread.RLock()                             # a backend may call part() while it is being loaded


class NotHere(OSError):
    """This machine cannot do it. .cap: a name of NAMES (or a family with more than one name); .why: the backend's reason."""

    def __init__(self, cap, why):
        super().__init__(errno.ENOSYS, _sentence(cap, why))
        self.cap, self.why = cap, why

    def __str__(self):
        return self.strerror


def _sentence(cap, why):
    meaning = ' (%s)' % NAMES[cap][1] if cap in NAMES else ''
    return 'this machine cannot do it: it has no %s%s: %s' % (cap, meaning, why)


def _load(path, module):
    """The file at path as a module of that name, loaded once."""
    with _lock:
        if path in _loaded:
            return _loaded[path]
        import importlib.util
        spec = importlib.util.spec_from_file_location(module, path)
        m = importlib.util.module_from_spec(spec)
        sys.modules[module] = m
        done = False
        try:
            spec.loader.exec_module(m)
            done = True
        finally:
            if not done:
                sys.modules.pop(module, None)
        _loaded[path] = m
        return m


def _names(family):
    return [n for n in NAMES if NAMES[n][0] == family]


def backend(family):
    """The backend module of a family on this platform; where there is none, an object whose functions raise NotHere.
    A backend that is there and does not load raises what loading raised."""
    if family not in FAMILIES:
        raise ValueError('no family is named %r' % (family,))
    folder = ROWS.get(name(), {}).get(family)
    if folder:
        path = os.path.join(HERE, folder, 'b_%s.py' % family)
        if path in _loaded or os.path.exists(path):
            return _load(path, 'plat_%s_%s' % (folder, family))
        why = NOT_BUILT
    else:
        why = 'nothing in aos gives it on %s' % name()
    with _lock:
        if (family, why) not in _none:
            _none[family, why] = _load(_NONE_PY, 'plat_none').Backend(family, why, _names(family), NotHere)
        return _none[family, why]


def part(folder, name):
    """A second file of a backend, <folder>/<name>.py, loaded once. A file that is not there raises."""
    if name in FAMILIES:
        raise ValueError('a part must not have the name of a family: %r' % (name,))
    return _load(os.path.join(HERE, folder, name + '.py'), 'plat_%s_%s' % (folder, name))


def _answers(family):
    """{name: '' or why} of one family, all its names."""
    try:
        said = backend(family).caps()
    except (OSError, ImportError) as e:
        said = dict.fromkeys(_names(family), str(e) or type(e).__name__)
    return {n: said.get(n, NOT_BUILT) for n in _names(family)}


def caps():
    """{name: '' or why it is missing}, all the names. Starts no process."""
    said = {}
    for family in FAMILIES:
        said.update(_answers(family))
    return {n: said[n] for n in NAMES}


def why_not(cap):
    """'' when this machine has the capability, else why not. A name that is not on the list is a ValueError."""
    if cap not in NAMES:
        raise ValueError('no capability is named %r' % (cap,))
    return _answers(NAMES[cap][0])[cap]


def lacks(what, cap, none):
    """The sentence of a refusal: what was called, what is missing and why, what was not done."""
    why = why_not(cap)
    return '%s: %s; %s' % (what, _sentence(cap, why), none)
