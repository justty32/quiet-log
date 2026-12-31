"""req: requests to aos from a Python program: run, ls, rm, ask. What comes back is always one of three: done, not done, not known.

Done = the function returns. Anything else raises, so a caller that checks nothing never takes it for done:
  NotDone  refused, or it never got there: nothing was done; it may be sent again.
  Unknown  no whole answer (too slow, aos or X died): it may have been done. Look before you send it again.
  Pending  an Unknown: X has it and is not finished (exit code 3). Never send it again; its .id gets the answer later.
A program outside aos: sys.path.append(os.environ["AOS_HOME"] + "/lib"); from aos_tool import req"""
import json
import os
import shutil
import subprocess
from aos_tool.layer import platproc

REFUSED = (1, 2, 5, 126, 127)   # "Common exit codes" in aos-spec/base; 5: blocked by a limit. A code not known here is Unknown
WITHDRAWN = 124                 # `agent ask`: its -t ran out and the message was taken back
LATE = 30                       # s: ask waits this much longer than the agent, whose own answer to a time out says more


class ReqError(Exception):
    """Not known to be done. str(e): why. code: the exit code, None when there was none. text: all it printed. id: see Pending."""

    def __init__(self, why, code=None, text=None, id=None):
        super().__init__(why)
        self.code, self.text, self.id = code, why if text is None else text, id


class NotDone(ReqError):
    """Nothing was done; it may be sent again."""


class Unknown(ReqError):
    """It may or may not have been done: look before you send it again."""


class Pending(Unknown):
    """Accepted, not finished: do not send it again. id: the last line printed; for a message that is its id (see ask)."""


def aos_cmd():
    """The path of the command aos: $AOS_HOME/bin/aos, else the one on PATH, else None."""
    p = os.path.join(os.environ.get("AOS_HOME") or "/nonexistent", "bin", "aos")
    return p if platproc.runnable(p) else shutil.which("aos")


def run(root, *words, stdin="", timeout=60):
    """Send one request, `aos req <root> <words...>`, and return its stdout (str) when it was done (exit code 0).

    stdin: str or bytes, any length; the caller's own stdin is never read. timeout: seconds, then Unknown.
    Raises NotDone, Unknown or Pending. A yes-or-no call that answers "no" (exit code 1) is a NotDone too."""
    words, aos = [str(w) for w in words], aos_cmd()
    data = stdin.encode() if isinstance(stdin, str) else stdin
    what = "aos req %s %s" % (root, " ".join(words))
    if aos is None:
        raise NotDone("no aos: neither $AOS_HOME/bin/aos nor aos on PATH", 127)
    try:
        p = subprocess.run(platproc.argv_of(aos, ["req", str(root)] + words), input=data, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Unknown("no answer in %g s: %s" % (timeout, what), text="no answer in %g s" % timeout) from None
    except OSError as e:
        raise NotDone("cannot run aos: %s" % e, 126, str(e)) from e
    out, err = p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")
    code, own = p.returncode, (err.splitlines() or [""])[-1]
    if code == 0:
        return out
    text = (out + err).strip()
    args = "%s: exit %d: %s" % (what, code, text), code, text
    if code == 3:
        raise Pending(*args, id=out.strip().split("\n")[-1])
    if code == 1 and own.startswith("aos: ") and not own.startswith("aos: warning: "):
        raise Unknown(*args)            # aos itself broke, perhaps after it had sent the request
    raise (NotDone if code in REFUSED or code == WITHDRAWN and words[:2] == ["agent", "ask"] else Unknown)(*args)


def ls(kernel, timeout=60):
    """The procs under a kernel, stopped ones too: {name: its row of `kernel ls -j`, a dict with "status", "kind", ...}.

    {} means there are none. When the kernel cannot be asked it raises NotDone, also after a time out: a look changes nothing."""
    try:
        out = run(kernel, "kernel", "ls", "-j", timeout=timeout)
        return {row["id"]: row for row in map(json.loads, filter(None, out.split("\n")))}
    except ReqError as e:
        raise NotDone(str(e), e.code, e.text) from e
    except (ValueError, KeyError, TypeError) as e:
        raise NotDone("kernel ls -j of %s printed something else: %s" % (kernel, out[:200]), 0, out) from e


def rm(kernel, name, timeout=120):
    """Stop a proc and delete its folder, history and all (`kernel rm --kill`), then look that it is gone.

    True: it was there and is gone. False: there was none of that name. NotDone: it is still there, str(e) says why.
    Unknown: the kernel may still be at it, or could not be asked afterwards, or an added proc is off the list but may still run."""
    row = ls(kernel).get(name)
    if row is None:
        return False
    failed = None
    try:
        run(kernel, "kernel", "rm", "--kill", name, timeout=timeout)
    except ReqError as e:
        failed = e
    try:
        left = name in ls(kernel)
    except NotDone as e:
        failed = failed or Unknown("rm of %s was answered, but the look after it failed: %s" % (name, e), e.code, e.text)
        left = True
    if left:
        raise failed or Unknown("rm was answered, but %s is listed under %s still, or again" % (name, kernel), 0)
    if failed and row.get("kind") != "exec":        # an exec'd one leaves the list last, an added one before it is stopped
        raise Unknown("%s is off the list, but may still run: %s" % (name, failed), failed.code, failed.text)
    return True


def ask(agent, text, timeout=600):
    """Say text to an agent, wait for its answer at most timeout seconds, and return the answer.

    NotDone: it did not take the message, or gave it back unread; you may ask again.
    Pending: it keeps the message and will still answer; do not ask again. The answer, later:
    run(agent, "agent", "listen", e.id, timeout=...); you may repeat it. A NotDone from it: no answer, str(e) says why.
    Unknown without an id: the agent died or hangs; look at its `agent history ls` before you ask again."""
    out = run(agent, "agent", "ask", "-t", timeout, stdin=text, timeout=timeout + LATE)
    return out[:-1] if out.endswith("\n") else out
