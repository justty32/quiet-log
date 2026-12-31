"""fsguard: what read_file, list_dir and write_file share: a time limit, error lines, names for kinds of files, and a hint to the nearest folder that exists.

The time limit: the work on the file system runs in a thread of its own, and the main thread waits at most LIMIT seconds; then it
prints a TimedOut line and calls os._exit(1), because a thread stuck in the kernel (a hung FUSE mount, a special file) cannot be
taken back. The agent has its own, much longer limit for any tool (agentbase.TOOL_TIMEOUT).
Every error is raised as Fail(code, reason); run() gives it to toolio.die, which prints "<tool>: error: <code> <reason>" and exits 1.
The reason must tell the model what to do next."""
import errno
import os
import stat
import sys
import threading

from aos_tool import toolio
from aos_tool.layer import platpath

LIMIT = 15      # seconds: how long one call may wait for the file system


class Fail(Exception):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code, self.reason = code, reason


def run(name, here, work, *, exact=False):
    """Called by a tool's .exec: read the arguments (checked against here/tooldef.json), run work(args) within the limit, print the text it returns (exact: as it is, no newline added)."""
    toolio.start(name)
    args = toolio.arguments(here)
    box = {}

    def body():
        try:
            box["out"] = work(args)
        except Fail as e:
            box["fail"] = e
        except OSError as e:
            box["fail"] = os_fail(e, args.get("path", "."))
        except BaseException as e:      # should not happen: printed as Crashed, as in toolio
            box["crash"] = e

    t = threading.Thread(target=body, daemon=True)
    t.start()
    t.join(LIMIT)
    if t.is_alive():
        print(toolio.error_line("TimedOut", "gave up after %d s: the file system did not answer for %s "
                                "(a hung mount, or a special file?); try another path" % (LIMIT, args.get("path", "."))),
              flush=True)
        os._exit(1)
    if "fail" in box:
        toolio.die(box["fail"].code, box["fail"].reason)
    if "crash" in box:
        e = box["crash"]
        sys.excepthook(type(e), e, e.__traceback__)
        sys.exit(1)
    out = box.get("out", "")
    sys.stdout.write(out if exact or out.endswith("\n") or not out else out + "\n")
    sys.stdout.flush()


def os_fail(e, path):
    """An OSError nobody expected, as an error line the model can understand."""
    if e.errno in (errno.EACCES, errno.EPERM):
        return Fail("NoPermission", "%s: permission denied" % path)
    if e.errno == errno.ELOOP:
        return Fail("LinkLoop", "%s: too many links (a link loop?)" % path)
    if e.errno == errno.ENAMETOOLONG:
        return Fail("PathBad", "%s: the name is too long" % path)
    if e.errno == errno.EROFS:
        return Fail("ReadOnly", "%s: that file system is read-only" % path)
    if e.errno == errno.ENOSPC:
        return Fail("DiskFull", "%s: no space left on the disk" % path)
    return Fail("OSError", "%s: %s" % (path, e.strerror or e))


def kind(mode):
    """st_mode -> the name of that kind, as the model sees it."""
    for test, name in ((stat.S_ISREG, "file"), (stat.S_ISDIR, "folder"), (stat.S_ISLNK, "link"),
                       (stat.S_ISFIFO, "fifo"), (stat.S_ISSOCK, "socket"), (stat.S_ISCHR, "device"),
                       (stat.S_ISBLK, "device")):
        if test(mode):
            return name
    return "other"


def missing(path, tool="list_dir"):
    """path is not there: find the nearest folder above it that is, and tell the model to list that one."""
    p = path.rstrip(platpath.SEPS) or "/"
    up = os.path.dirname(p)
    while up and not os.path.isdir(up):
        if up == os.path.dirname(up):
            break
        up = os.path.dirname(up)
    up = up or "."
    return Fail("FileMissing", '%s: no such file or folder; %s with "path": "%s" shows what is in the nearest folder '
                "above it that is there" % (path, tool, up))


def check_path(path):
    if path == "":
        raise Fail("ArgumentsBad", 'path is empty (give a file path; "." is the cwd)')
    if "\0" in path:
        raise Fail("ArgumentsBad", "path has a NUL character")
