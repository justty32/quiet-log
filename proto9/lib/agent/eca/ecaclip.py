# ecaclip.py: the clipboard of a relayed screen on the person's side: text the screen copies with OSC 52 is given to wl-copy where this terminal is on a Wayland desktop here.
# "The clipboard" in aos-spec/agent/eca/impl/screen-relay. Why: a CLI often copies in two ways at once, with wl-copy and with
# OSC 52. The terminal's own claim then comes second with an older input serial, the compositor refuses it, and a GTK
# terminal (ghostty) takes the clipboard for empty until the focus leaves all its windows. wl-copy's claims are never too old.
import base64
import os
import re
import shutil
import subprocess
import tempfile
import time
import platproc

TEXT_MAX = 1 << 20      # an OSC 52 longer than this is not held back: the terminal gets it
WAIT = 1                # s for wl-copy to take the clipboard (it does in some ms, then stays behind on its own)
AGAIN = 1               # s: the same text again within this is the same copy (tmux and the CLI each send one)

_WRITE = re.compile(rb'\x1b\]52;([a-z0-9]*);([A-Za-z0-9+/]+={0,2})(?:\x07|\x1b\\)')
_BEGUN = re.compile(rb'\x1b(?:\](?:5(?:2(?:;[a-z0-9]*(?:;[A-Za-z0-9+/]*={0,2}\x1b?)?)?)?)?)?\Z')      # the end of what came may be the start of one


def here(env):
    """Does wl-copy reach the clipboard of the person at this terminal? Not over ssh, nor in a tmux or screen (who looks
    at that one may sit elsewhere)."""
    return bool(env.get('WAYLAND_DISPLAY')) and shutil.which('wl-copy', path=env.get('PATH')) is not None and \
        not any(env.get(v) for v in ('SSH_CONNECTION', 'SSH_CLIENT', 'SSH_TTY', 'TMUX', 'STY'))


def wl_copy(text, primary):
    """-> did wl-copy take the clipboard (the primary selection when primary) with text (bytes)."""
    with tempfile.TemporaryFile() as fh:
        fh.write(text)
        fh.seek(0)
        try:
            p = platproc.start(platproc.Launch(['wl-copy', '--type', 'text/plain'] + ['--primary'] * primary), '/', fh, None, None)
        except OSError:
            return False
    try:
        return p.wait(WAIT) == 0
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        return False


class Clip:
    """feed(bytes of the screen) -> the bytes for the terminal, without the OSC 52 writes that went to copy(text, primary).
    Of several in one feed only the last is copied (the screen is not trusted: no flood of processes). When copy fails
    once, that write and all later ones go to the terminal."""
    def __init__(self, on, copy=wl_copy):
        self.on, self.copy, self.held, self.last = on, copy, b'', (None, 0)

    def feed(self, b):
        if not self.on:
            return b
        b = self.held + bytes(b)
        self.held = b''
        found = list(_WRITE.finditer(b))
        if found and not self._take(found[-1]):
            self.on = False
            return b
        out, i = bytearray(), 0
        for m in found:
            out += b[i:m.start()]
            i = m.end()
        m = _BEGUN.search(b, max(i, b.rfind(b'\x1b', i, len(b) - 1), 0)) if len(b) - i <= TEXT_MAX else None
        if m:
            self.held = b[m.start():]
        out += b[i:m.start() if m else len(b)]
        return bytes(out)

    def _take(self, m):
        which, data = m.groups()
        primary = which[:1] in (b'p', b's')
        data = data.rstrip(b'=')
        if len(data) % 4 == 1:      # no base64: nothing to copy
            return True
        text = base64.b64decode(data + b'=' * (-len(data) % 4))
        now = time.monotonic()
        if self.last[0] != (text, primary) or now - self.last[1] > AGAIN:
            if not self.copy(text, primary):
                return False
            self.last = ((text, primary), time.monotonic())
        return True


def onto(q):
    """What a relay started in this terminal calls with the screen's bytes: what is for the terminal goes to the end of q."""
    clip = Clip(here(os.environ))
    return lambda b: q.extend(clip.feed(b))
