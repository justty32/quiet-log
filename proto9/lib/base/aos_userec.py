# aos_userec.py: the record X/use/<writer>.json of what a proc uses: written whole, and read as untrusted input ("Reading a record" in aos-spec/proc/kernel/costs/use).
# write returns '' or why not; read never raises on what is in the folder: what is not a record is left out.
import datetime
import json
import os
import re
import secrets
import stat

import aos_json
import aos_use as U
import platpath

MAXOUT = 1 << 20          # bytes of one record
FILES_MAX = 64            # records read of one proc, self and below before the others
SCAN_MAX = 4096           # names looked at in use/
WRITER_MAX = 200          # bytes of a writer's name: the temp file's name is longer and has its limit too
NUMBER_MAX = 2 ** 63      # a larger number is nobody's count, and sums of huge ones fail
AT = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,9})?Z', re.ASCII)
_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _text(x):
    """Is x a str that can be written as UTF-8 (JSON can name half a character)."""
    if not isinstance(x, str):
        return False
    try:
        x.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return True


def _number(x):
    """None, or a number from 0 to NUMBER_MAX; never a bool, a NaN or an infinity."""
    return x is None or type(x) in (int, float) and 0 <= x <= NUMBER_MAX      # a NaN and an infinity fail the range


def _count(x):
    return type(x) is int and 0 <= x <= NUMBER_MAX


def _writer_ok(name):
    """Can name be a <writer>: a file name of its own that does not start with a dot."""
    return (_text(name) and 0 < len(name.encode('utf-8')) <= WRITER_MAX and not name.startswith('.') and platpath.is_name(name)
            and name.isprintable())


def _line_why(v, below):
    """'' when v is a line of a record (below: of below.json), else why not."""
    if not isinstance(v, dict) or U.WHAT not in v:
        return f'a line is an object with "{U.WHAT}"'
    for k, x in v.items():
        if k in U.NUMBERS:
            ok = _number(x)
        elif k in (U.UNIT, U.SAYS, U.NOTE):
            ok = x is None or _text(x)
        elif k == U.WHAT:
            ok = _text(x) and x.splitlines() == [x] or x is None and below
        elif k == U.LACKS:
            ok = _count(x) and (below or x <= 1)
        elif k == U.SUM:
            ok = x in (U.SUMS if below else (U.SUM_SAME,))
        elif k == U.PART:
            ok = below and x in (U.PART_BELOW, U.PART_GONE)
        elif k == U.SILENT:
            ok = below and _count(x)
        elif k == U.STATE:
            ok = below and _text(x)
        else:
            ok = False
        if not ok:
            return f'"{str(k)[:40]}" is not allowed, or its value is not'
    numbers = any(k in v for k in U.NUMBERS)
    if numbers and U.SILENT in v:
        return f'"{U.SILENT}" is on a line with a number'
    if v[U.WHAT] is None and (numbers or U.SAYS in v or U.STATE not in v):
        return f'"{U.WHAT}" is null on a line that is not a hole'
    return ''


def _why(doc, writer):
    """'' when doc is the record of writer, else why not."""
    if not isinstance(doc, dict) or set(doc) != {U.S_EPOCH, U.S_AT, U.R_LINES}:
        return f'a record is an object with "{U.S_EPOCH}", "{U.S_AT}" and "{U.R_LINES}"'
    if not _text(doc[U.S_EPOCH]) or not doc[U.S_EPOCH]:
        return f'"{U.S_EPOCH}" is not a name'
    at = doc[U.S_AT]
    try:
        if not isinstance(at, str) or not AT.fullmatch(at):
            raise ValueError
        datetime.datetime.strptime(at[:19], '%Y-%m-%dT%H:%M:%S')
    except ValueError:
        return f'"{U.S_AT}" is not a time as YYYY-MM-DDTHH:MM:SS[.fff]Z'
    if not isinstance(doc[U.R_LINES], list):
        return f'"{U.R_LINES}" is not a list'
    for v in doc[U.R_LINES]:
        why = _line_why(v, writer == U.WRITER_BELOW)
        if why:
            return why
    return ''


def write(root, writer, lines, epoch, at=None):
    """Write lines as root/use/<writer>.json, whole (a temp file, then a rename); the folder is made when missing, and a link
    in its place is not followed. at None: now. -> '' or why not (nothing is changed then)."""
    if not _writer_ok(writer):
        return f'{writer!r:.80} cannot be a writer\'s name'
    if at is None:
        at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    doc = {U.S_EPOCH: epoch, U.S_AT: at, U.R_LINES: lines}
    why = _why(doc, writer)
    if why:
        return why
    data = (json.dumps(doc, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    if len(data) > MAXOUT:
        return f'the record would be over {MAXOUT} bytes'
    folder = os.path.join(root, U.USE_DIR)
    name, tmp = writer + U.REC_SUFFIX, f'.{writer}.{secrets.token_hex(8)}.tmp'
    try:
        try:
            os.mkdir(folder)
        except FileExistsError:
            pass
        d = os.open(folder, _DIR)
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o666, dir_fd=d)
            try:
                with os.fdopen(fd, 'wb') as fh:
                    fh.write(data)
                os.rename(tmp, name, src_dir_fd=d, dst_dir_fd=d)
            except BaseException:
                try:
                    os.unlink(tmp, dir_fd=d)
                except OSError:
                    pass
                raise
        finally:
            os.close(d)
    except OSError as e:
        return f'{os.path.join(folder, name)} is not written: {e.strerror or e}'
    return ''


def _one(d, writer):
    """The record of writer in the open folder d, or None."""
    try:
        fd = os.open(writer + U.REC_SUFFIX, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=d)
        with os.fdopen(fd, 'rb') as fh:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return None
            data = fh.read(MAXOUT + 1)
        if len(data) > MAXOUT:
            return None
        doc = aos_json.loads(data.decode('utf-8'))
    except (OSError, ValueError):
        return None
    if _why(doc, writer):
        return None
    doc[U.R_LINES] = [v for v in doc[U.R_LINES] if v[U.WHAT] not in U.MEASURED]
    return doc


def read(root):
    """-> {writer: record} of the well formed records in root/use, at most FILES_MAX; lines of cpu, mem and proc are dropped."""
    try:
        d = os.open(os.path.join(root, U.USE_DIR), _DIR)
    except (OSError, ValueError):
        return {}
    first, others = [U.WRITER_SELF, U.WRITER_BELOW], []
    try:
        try:
            with os.scandir(d) as entries:
                for n, e in enumerate(entries):
                    if n >= SCAN_MAX:
                        break
                    w = e.name[:-len(U.REC_SUFFIX)]
                    if e.name.endswith(U.REC_SUFFIX) and _writer_ok(w) and w not in first:
                        others.append(w)
        except OSError:
            pass
        there = []
        for w in first:
            try:
                os.stat(w + U.REC_SUFFIX, dir_fd=d, follow_symlinks=False)
                there.append(w)
            except OSError:
                pass
        got = {w: _one(d, w) for w in (there + sorted(others))[:FILES_MAX]}
    finally:
        os.close(d)
    return {w: doc for w, doc in got.items() if doc is not None}
