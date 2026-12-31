# aos_waitnote.py: notes on stderr for a person waiting on a terminal (aos req|call X agent ask; eca open -a --wait): what the wait is for.
# The caller's side only (an agent command never prints to stderr). Only when stderr is a terminal: a daemon thread asks
# X "agent status" (open also "eca peek status"), the first time after FIRST s without a reply, then every EVERY s. It
# never writes to stdout, changes no exit code and holds nothing up; stop() before the reply is shown. X's words are not
# trusted: made plain, one line, cut.
import calendar
import os
import re
import sys
import threading
import time

import aos_req
import platproc
from aos_plain import plain

FIRST = 0.5         # s without a reply before the first note
EVERY = 60          # s between two notes
SETTLE = 2.0        # s more before "a slot of the eca kernel" is said (a free one is taken within that)
ASK_TIME = 5        # s a question to X may take
REPLY_MAX = 65536   # bytes of an answer of X's
WORDS_MAX = 160     # characters of one piece of X's words shown
ASK_VALUE = ('--timeout', '--from', '--image')      # agent ask's flags that take the next word


def cut(text):
    """X's words -> one plain line, at most WORDS_MAX characters."""
    s = ' '.join(plain(text).split())
    return s if len(s) <= WORDS_MAX else s[:WORDS_MAX - 3] + '...'


def ago(s):
    s = max(0, int(s))
    if s < 60:
        return f'{s} s'
    return f'{s // 60} min' if s < 3600 else f'{s // 3600} h {s % 3600 // 60} min'


def clock(t):
    """The time t here, to the minute; with the date when it is not today's."""
    at = time.localtime(t)
    return time.strftime('%H:%M' if at[:3] == time.localtime()[:3] else '%m-%d %H:%M', at)


def from_time(t):
    """"since 09:01 (4 min)" of the time t here."""
    return f' since {clock(t)} ({ago(time.time() - t)})'


def since(utc):
    """"since 09:01 (4 min)" of a time status gives (UTC); '' when it cannot be read."""
    try:
        return from_time(calendar.timegm(time.strptime(utc, '%Y-%m-%dT%H:%M:%SZ')))
    except (ValueError, OverflowError, OSError):
        return ''


def ask_x(x, argv):
    """-> the lines X answers argv with, or [] (not there, not in time, not 0)."""
    rc, text = aos_req.capture(x, argv, timeout=ASK_TIME, maxout=REPLY_MAX)
    return text.split('\n') if rc == 0 else []


def status(x):
    """"agent status" of X as a dict: state, and of round / compact / background / yielded what is there; None: not to
    be had."""
    lines = ask_x(x, ['agent', 'status'])
    if not lines or lines[0] not in ('idle', 'busy', 'paused', 'stopping'):
        return None
    d = {'state': lines[0]}
    for line in lines[1:]:
        m = re.match(r'round: (\S+) (.+?) since (\S+Z) step ', line)
        if m:
            phase = 'the model call' if m[2] == 'llm' else m[2]
            d['round'] = (cut(m[1]), cut(phase), m[3])
        m = re.match(r'compacting: .+? since (\S+Z), asked (\S+Z)', line)
        if m:
            d['compact'] = m[2]
        m = re.match(r'background: (.+?) since (\S+Z)(?:: (.*))?$', line)
        if m:
            d['background'] = (m[2], cut(m[3] or m[1]))
        m = re.match(r'yielded: .*? since (\S+Z) ', line)
        if m:
            d['yielded'] = m[1]
    return d


class Notes:
    """One thread of notes. say(first, start, done) -> the lines of one note ([]: nothing to say now; start: time.monotonic()
    the waiting began); after: an Event the
    wait for the first note begins at."""

    def __init__(self, say, after=None):
        self.say, self.after = say, after
        self.done, self.lock = threading.Event(), threading.Lock()
        self.stdin = None
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            if self.after:
                self.after.wait()
            start, first = time.monotonic(), True
            pause = FIRST
            while not self.done.wait(pause):
                lines = self.say(first, start, self.done)
                with self.lock:
                    if self.done.is_set():
                        return
                    for line in lines:
                        sys.stderr.write(f'aos: {line}\n')
                    sys.stderr.flush()
                first, pause = False, EVERY
        except Exception:      # a note is never worth a traceback, nor the call
            pass

    def stop(self):
        """No note after this."""
        with self.lock:
            self.done.set()


def on_terminal():
    try:
        return sys.stderr is not None and sys.stderr.isatty()
    except (OSError, ValueError):
        return False


class Tap:
    """stdin as it is passed on, with an Event set at its end."""

    def __init__(self, f):
        self.f, self.end = f, threading.Event()

    def seen(self, b):
        if not b:
            self.end.set()
        return b

    def read1(self, n=65536):
        return self.seen(self.f.read1(n) if hasattr(self.f, 'read1') else self.f.read(n))

    def read(self):
        b = self.f.read()
        self.end.set()
        return b


def has_words(rest):
    """Has "agent ask <rest>" words of its own (else X takes stdin, and waits for its end)?"""
    i = 0
    while i < len(rest):
        w = rest[i]
        if w == '--':
            return i + 1 < len(rest)
        if not w.startswith('-') or w == '-':
            return True
        if w == '-t' or (w.startswith('--') and '=' not in w and any(f.startswith(w) for f in ASK_VALUE)):
            i += 1
        i += 1
    return False


def ask(x, words):
    """The notes of "agent ask ..." sent to x (words: all of them) -> Notes, or None (stderr is no terminal). Its stdin
    (when not None) is what to pass on as the request's: with no words the notes begin at its end."""
    if not on_terminal():
        return None
    name = cut(os.path.basename(os.path.abspath(x))) or cut(x)
    tap = None
    if not has_words(words[2:]) and sys.stdin:
        tap = Tap(sys.stdin.buffer)

    def say(first, start, done):
        d = status(x)
        waited = time.monotonic() - start      # after the question: it may have taken its whole time
        if d is None:
            return [f'still waiting ({ago(waited)}) for {name}']
        s, bg = d['state'], d.get('background')
        if 'compact' in d:
            what = f'{name} is compacting its history{since(d["compact"])}'
        elif s == 'stopping':
            what = f'{name} is stopping'
        elif s == 'paused':
            what = f'{name} is paused (aos req {platproc.one_line([x])} agent ctl resume lets it go on)'
        elif 'yielded' in d:
            what = f'{name} holds its rounds while a person has the screen{since(d["yielded"])}'
        elif s == 'busy':
            r = d.get('round')
            what = f'{name} is busy' + (f': round {r[0]}, {r[1]},{since(r[2])}' if r else '')
            if bg:
                what += f'; in the background: {bg[1]}'
        elif bg:
            what = f'{name} is idle; a CLI stays for background work{since(bg[0])}: {bg[1]}'
        else:
            what = f'{name} is idle' + (' and starting on it' if first else '')
        return [f'the message is with {name}; {what}' if first else f'still waiting ({ago(waited)}) for {name}: {what}']

    notes = Notes(say, tap and tap.end)
    notes.stdin = tap
    return notes


def open_wait(x, seconds):
    """The notes of "eca open --wait <seconds>" to the eca x -> Notes, or None (stderr is no terminal)."""
    if not on_terminal():
        return None
    name = cut(os.path.basename(os.path.abspath(x))) or cut(x)
    asked = time.time()
    end = asked + seconds
    X = platproc.one_line([x])

    def peek():
        got = {}
        for line in ask_x(x, ['eca', 'peek', 'status']):
            k, sep, v = line.partition(': ')
            if sep:
                got[k] = v
        return got

    def waits_for(d):
        """-> (what is waited for, what an open without --wait does to it or None, is it a CLI that stays)."""
        r, bg = d.get('round'), d.get('background')
        if 'compact' in d:
            return f'the compact of {name}{since(d["compact"])}', 'the compact is stopped and fails', False
        if d['state'] == 'stopping':
            return f'{name}, which is stopping', None, False
        if d['state'] == 'busy':
            what = f'round {r[0]} of {name} ({r[1]}{since(r[2])})' if r else f'{name}, which is busy'
            if bg:
                what += f', in the background: {bg[1]}'
            return what, 'the round gives way and runs again later', False
        if bg:
            return (f'the CLI that stays at {name}{since(bg[0])}, running: {bg[1]}', 'it ends that background work', True)
        return None

    def say(first, start, done):
        d = status(x)
        waited = time.monotonic() - start
        until = f'gives up at {clock(end)}'
        if d is None:
            return [f'still waiting ({ago(waited)}) for {name}; {until}']
        p = peek()
        got = waits_for(d)
        if got is None:      # nothing runs and nothing stays
            if first and ('slot' not in p or done.wait(SETTLE) or not peek().get('screen', '').startswith('closed')):
                return []
            got = ('a slot of the eca kernel' if 'slot' in p else f'{name} to open its screen') + from_time(asked), None, False
        what, effect, stays = got
        lines = [f'waiting for {what}; {until}' if first else f'still waiting ({ago(waited)}) for {what}; {until}']
        if effect and p.get('cli', '').split(' ')[0] == 'claude':      # "Which CLIs can give way": claude
            lines.append(f'to come in now: Ctrl-C, then: aos call {X} eca open -a   (no --wait: {effect})')
        elif stays:
            lines.append(f'to end that work: aos req {X} eca close')
        return lines

    return Notes(say)
