"""readfile: the body of read_file: prints a text file as it is, and when it is too big stops at the limit with a last line `[more] ...` that says where to go on.

Arguments: path (relative to the cwd), start (first line, from 1), lines (how many at most), max_bytes (how much one call prints,
default 20000, at most 200000), line_numbers (true: each line starts with its number in the file and a TAB; these count towards
max_bytes, but the bytes named in [more] are those of the file alone; note lines get no number).
Any file may be read (only writing is limited to certain folders); a hung file system is caught by the limit in fsguard. Only plain
files are opened, no folder, fifo, device or socket: opening a fifo waits for a writer, and /dev/zero has no end. A NUL in the first
8192 bytes means it is not text. A file that is not valid UTF-8 is still printed, bad bytes as U+FFFD, with a [note] line.
When all of it fits and start, lines and line_numbers are not given, the output is the file itself and nothing else (an empty file
prints [empty])."""
import os
import stat

from aos_tool import fsguard
from aos_tool.fsguard import Fail

CAP, CAP_MAX, SNIFF = 20000, 200000, 8192


def line(f, keep):
    """The next line: keeps its first keep bytes, returns (kept, full length); (b"", 0) at the end of the file. A very long line is never held in memory whole."""
    got, total = b"", 0
    while True:
        piece = f.readline(65536)
        if not piece:
            return got, total
        total += len(piece)
        if len(got) < keep:
            got += piece[:keep - len(got)]
        if piece.endswith(b"\n"):
            return got, total


def trim(b):
    """Drop half a character at the end, when the cut fell inside a UTF-8 character."""
    for k in range(1, min(4, len(b)) + 1):
        c = b[-k]
        if c & 0xC0 == 0x80:
            continue
        if c >= 0xC0 and (2 if c < 0xE0 else 3 if c < 0xF0 else 4) > k:
            return b[:-k]
        break
    return b


def opened(path):
    """Check that path is a plain file and return (stat, the open file); otherwise raise a Fail the model can understand."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        raise fsguard.missing(path)
    except NotADirectoryError:
        raise Fail("NotAFolder", "%s: a step on the way is a file, not a folder" % path)
    if stat.S_ISDIR(st.st_mode):
        raise Fail("IsFolder", '%s is a folder, not a file; list_dir with "path": "%s" shows what is in it' % (path, path))
    if not stat.S_ISREG(st.st_mode):
        raise Fail("NotAFile", "%s is a %s, not a plain file; read_file reads plain text files only"
                   % (path, fsguard.kind(st.st_mode)))
    return st, open(path, "rb")


def work(a):
    path = a["path"]
    fsguard.check_path(path)
    start, want, cap, number = a.get("start", 1), a.get("lines"), a.get("max_bytes", CAP), a.get("line_numbers", False)
    if cap > CAP_MAX:
        raise Fail("ArgumentsBad", "max_bytes must be at most %d" % CAP_MAX)
    st, f = opened(path)
    with f:
        head = f.read(SNIFF)
        if b"\0" in head:
            raise Fail("NotText", "%s does not look like text (a NUL byte at byte %d; %d bytes in all); read_file reads "
                       "text files only" % (path, head.index(b"\0"), st.st_size))
        f.seek(0)
        n = 0                                   # lines read so far
        while n < start - 1:
            if line(f, 0)[1] == 0:
                break
            n += 1
        if n < start - 1 or (start > 1 and not f.read(1)):
            if n == 0:
                return "[empty] %s has 0 bytes\n" % path
            raise Fail("StartPastEnd", '%s has only %d lines; give a "start" from 1 to %d' % (path, n, n))
        if start > 1:
            f.seek(-1, os.SEEK_CUR)
        shown, used, extra, notes, nxt = [], 0, 0, [], None      # used: bytes of the file; extra: those of the line numbers
        while want is None or len(shown) < want:
            got, total = line(f, cap)
            if total == 0:
                break
            n += 1
            tag = b"%d\t" % n if number else b""
            if used + extra + total + len(tag) <= cap:
                shown.append(tag + got)
                used += total
                extra += len(tag)
                continue
            if not shown:                       # the first line alone is over the limit: print its first cap bytes
                got = trim(got)
                shown.append(tag + got)
                used = len(got)
                more = ('give a bigger "max_bytes" (up to %d) to see more of it' % CAP_MAX if cap < CAP_MAX
                        else "this tool shows no more of that line")
                notes.append("[more] line %d is %d bytes long, only its first %d shown; %s; the next line is "
                             '"start": %d' % (n, total, used, more, n + 1))
            else:
                nxt = n
                n -= 1
            break
        else:
            if f.read(1):
                nxt = n + 1
        if not shown and start == 1:
            return "[empty] %s has 0 bytes\n" % path
    if nxt is not None:
        size = " of %d" % st.st_size if st.st_size else ""
        notes.append('[more] lines %d to %d shown (%d%s bytes); next: "start": %d' % (start, n, used, size, nxt))
    raw = b"".join(shown)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", "replace")
        notes.insert(0, "[note] not valid UTF-8: the bad bytes are shown as U+FFFD")
    if notes:
        text = (text if text.endswith("\n") or not text else text + "\n") + "\n".join(notes) + "\n"
    return text


def main(here):
    fsguard.run("read_file", here, work, exact=True)
