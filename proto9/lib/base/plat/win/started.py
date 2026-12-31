# started.py: what goes with a program started here: its job, an event that asks it to stop, and a record of who it is; a part of b_proc.
# All three have names made of one random word, and the program holds a handle of each, so they last as long as it does. Its environment says the
# word and the handles (VAR): so another process finds them by the pid, and the program itself also in a box, where it sees no name from outside.
# Who can reach them by name: programs of the same session outside a box. One of the same user could end the program anyway. One in a box can
# neither open nor make a name outside it (tried by every path to the names; another box has other names again). What a program was not given
# by who started it, it makes under a name others can work out (by_pid_word): when that name is taken it makes its own without a name (make).
import ctypes
import os
import secrets

import plat

s = plat.part('win', 'sys32')
k, need = s.k, s.need

VAR = 'AOS_STARTED'      # <word>:<record>:<event>:<job>, the last three as numbers of handles
KILLED = 0xFFFFFFF7      # the exit code of what is ended here: -9, which start's Popen says too, as on posix


class Record(ctypes.Structure):
    """first: the process that was started; now: the one it became (become), else the same; hears: it called on_stop.
    env, long: the AOS_ names it was started with, NAME=value ended by NUL each, and how many bytes (long 0: not kept)."""
    _fields_ = [('first', ctypes.c_uint64 * 2), ('now', ctypes.c_uint64 * 2), ('hears', ctypes.c_uint32), ('long', ctypes.c_uint32), ('env', ctypes.c_char * 8192)]


class Started:
    """The three, open here. close() lets go; it ends nothing."""

    def __init__(self, word, record, event, job):
        self.word, self.record, self.event, self.job = word, record, event, job
        self._at = k.MapViewOfFile(record, 0x6, 0, 0, ctypes.sizeof(Record))      # read and write
        self.about = Record.from_address(need(self._at))

    def var(self):
        return '%s:%d:%d:%d' % (self.word, self.record, self.event, self.job)

    def handles(self):
        return [self.record, self.event, self.job]

    def is_of(self, ident):
        return ident is not None and tuple(ident) in (tuple(self.about.first), tuple(self.about.now))

    def keep_env(self, env):
        """env: what the program is started with. Another process can read only the environment of now, and aos's programs take the AOS_ names out of theirs."""
        text = ''.join('%s=%s\0' % (n.upper(), v) for n, v in env.items() if n.upper().startswith('AOS_') and n.upper() != VAR).encode('utf-8', 'surrogatepass')
        self.about.long = 0
        if 0 < len(text) <= Record.env.size:
            ctypes.memmove(self._at + Record.env.offset, text, len(text))
            self.about.long = len(text)

    def env(self):
        """{NAME: value} of keep_env, or None."""
        text = ctypes.string_at(self._at + Record.env.offset, min(self.about.long, Record.env.size)).decode('utf-8', 'surrogatepass')
        return dict(x.split('=', 1) for x in text.split('\0') if '=' in x) or None

    def close(self):
        if self._at:
            k.UnmapViewOfFile(self._at)
            self._at = self.about = None
            for h in self.handles():
                k.CloseHandle(h)

    def pids(self):
        """The pids of all that is alive in the job."""
        n = 64
        while True:
            buf = (ctypes.c_size_t * (n + 1))()      # two 32-bit counts, then the pids
            ok = k.QueryInformationJobObject(self.job, 3, buf, ctypes.sizeof(buf), None)
            if ok or ctypes.get_last_error() != 234:      # 234: there are more
                need(ok)
                return [buf[i + 1] for i in range(buf[0] >> 32)]
            n *= 4


def _names(word):
    return ['Local\\aos-%s-%s' % (kind, word) for kind in ('record', 'event', 'job')]


def make(word=None):
    word = word or secrets.token_hex(8)
    record, event, job = _names(word)
    made, taken = [], False
    for f, args in ((k.CreateFileMappingW, (-1, None, 0x4, 0, ctypes.sizeof(Record), record)), (k.CreateEventW, (None, True, False, event)),
                    (k.CreateJobObjectW, (None, job))):
        ctypes.set_last_error(0)
        made.append(need(f(*args)))
        taken = taken or ctypes.get_last_error() == 183      # somebody made it before: what we got is theirs
    if not taken:
        return Started(word, *made)
    for h in made:
        k.CloseHandle(h)
    return Started(word, need(k.CreateFileMappingW(-1, None, 0x4, 0, ctypes.sizeof(Record), None)), need(k.CreateEventW(None, True, False, None)),
                   need(k.CreateJobObjectW(None, None)))


def by_word(word):
    """The three by their names, or None when they are gone (or this process is in a box and they are not)."""
    got = []
    rights = (k.OpenFileMappingW, 0x6), (k.OpenEventW, 0x100002), (k.OpenJobObjectW, 0x10000C)      # read and write; set and wait; ask and end
    for name, (opened, right) in zip(_names(word), rights):
        h = opened(right, False, name)
        if not h:
            for x in got:
                k.CloseHandle(x)
            return None
        got.append(h)
    return Started(word, *got)


def by_pid_word(ident):
    return 'pid-%d-%d' % tuple(ident)


def word_of(pid):
    """The word in the environment of pid: that of the last start above it; '' when there is none or it cannot be read."""
    try:
        return s.environ(pid).get(VAR, '').partition(':')[0]
    except OSError:
        return ''


def env_of(pid):
    """The environment of pid as it is now, but the AOS_ names as it was started with, when it was started here. OSError when it cannot be read."""
    now = s.environ(pid)
    word = now.get(VAR, '').partition(':')[0]
    got = by_word(word) if word else None
    if got:
        try:
            first = got.env() if got.is_of(s.ident(pid)) else None      # else the word is that of a program above it
            if first:
                now = {**{n: v for n, v in now.items() if not n.startswith('AOS_') or n == VAR}, **first}
        finally:
            got.close()
    return now


def of(ident):
    """What goes with the process ident, or None: it was not started here and never called on_stop."""
    for w in (word_of(ident[0]), by_pid_word(ident)):      # the word may be that of a program above it: then is_of says no
        got = by_word(w) if w else None
        if got and got.is_of(ident):
            return got
        if got:
            got.close()
    return None


_mine = []


def mine():
    """What goes with this very process: handed in by who started it, else made now (nobody can be told of it but by the pid); always the same."""
    if not _mine:
        _mine.append(_find())
    return _mine[0]


def _find():
    me, text = s.ident(os.getpid()), os.environ.get(VAR, '').split(':')
    if len(text) == 4 and all(x.isdigit() for x in text[1:]):
        try:
            got = Started(text[0], *map(int, text[1:]))      # numbers of handles of a program above mean nothing here, or something else
            if got.is_of(me):
                return got
            k.UnmapViewOfFile(got._at)
        except OSError:
            pass
    got = make(by_pid_word(me))
    got.about.first[:] = got.about.now[:] = me
    return got
