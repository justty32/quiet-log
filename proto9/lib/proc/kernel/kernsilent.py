# kernsilent.py: the setting "use_silent" of K/kernel/conf.json ("A proc that cannot answer" in aos-spec/proc/kernel/costs/use):
# "stop" stops a proc that, some time after its start, neither lists kernel.use/v2 nor has a record in use/.
import errno
import io
import json
import os
import threading

import aos_lib as L
import aos_use as U
import aos_userec
import kernuse
import platfile

SILENT_WAIT = 30      # seconds after a start


def setting(conf):
    """-> (the value, a note for the kernel's log or ''). Read anew; a link or a strange file is not followed or waited on."""
    try:
        with io.TextIOWrapper(io.BufferedReader(platfile.open_plain(conf)), encoding='utf-8') as fh:
            d = json.load(fh)
    except FileNotFoundError:
        return U.SILENT_EMPTY, ''
    except (OSError, ValueError, RecursionError) as x:
        x = 'not a regular file' if getattr(x, 'errno', None) == errno.EINVAL else x
        return U.SILENT_EMPTY, f'{conf} cannot be read ({x}): "{U.USE_SILENT}" counts as "{U.SILENT_EMPTY}"'
    v = d.get(U.USE_SILENT, U.SILENT_EMPTY) if isinstance(d, dict) else U.SILENT_EMPTY
    if v in (U.SILENT_EMPTY, U.SILENT_STOP):
        return v, ''
    return U.SILENT_EMPTY, f'{conf}: "{U.USE_SILENT}" is {json.dumps(v)}: it counts as "{U.SILENT_EMPTY}"'


def after_start(k, e, p):
    """Look at the run p of entry e of kernel k once its time is up. A daemon: it holds up no shutdown."""
    t = threading.Timer(SILENT_WAIT, _look, (k, e, p))
    t.daemon = True
    try:
        t.start()
    except RuntimeError:      # no thread to be had now
        k.log(f'warning: no thread: "{U.USE_SILENT}" is not looked at for pid {p.pid}')


def _same(k, e, p):
    return not k.closed and e.get('popen') is p and e.get('status') == U.RUNNING and p.poll() is None


def _look(k, e, p):
    try:
        if not _same(k, e, p):
            return
        value, note = setting(os.path.join(k.dir, U.CONF_FILE))
        if note:
            k.log(note)
        if value != U.SILENT_STOP:
            return
        with k.lock:      # by the entry, not the id: a rename may have come
            i = next((i for i, x in k.procs.items() if x is e), None)
            if i is None or k.hold(i) is not e:
                return
        try:
            _stop(k, i, e, p)
        finally:
            k.release(e)
    except Exception as x:      # a thread of its own: say it, end
        k.log(f'warning: "{U.USE_SILENT}": {type(x).__name__}: {x}')


def _stop(k, i, e, p):
    """Stop the proc i as "kernel kill" does, when it says nothing of what it uses. The caller holds it."""
    root = os.path.join(k.pdir, i)
    since = e.get('since')
    if not _same(k, e, p) or kernuse._listed(root, U.FORMAT2)[0] or aos_userec.read(root):
        return
    said = []

    class Out:
        write = staticmethod(said.append)
    k.log(f'{i} is stopped: {SILENT_WAIT} s after its start it does not list {U.FORMAT2} and has no record in '
          f'{U.USE_DIR}/, and "{U.USE_SILENT}" is "{U.SILENT_STOP}"')
    if k.c_kill(i, e, Out, expected=since):
        k.log(L.one_line(f'{i} was not stopped: {"".join(map(str, said))}'))
