"""mail: the shared part of mail_send, mail_ls and mail_show: turns the arguments into `$AOS_AGENT_SELF agent mail send|ls|show ...` and passes the output and the exit code back as they are.

Two ways to answer a letter: re = the number of a letter still in the mailbox (--re; with to as well, the answer goes elsewhere); once
it has been read and is gone, to + re_id (its "id", the id: line that mail_show printed), which goes as "re" into the JSON of -j. When
--re fails because the letter is gone, one more line tells the model to do it that way.

Which agent this is comes from AOS_AGENT_SELF in the env, which an agent sets when it runs a tool; without it nothing is called.
The sender is always the owner of the mailbox, so these tools take no "from". The title goes in the JSON of -j."""
import json
import os
import shutil
import subprocess
import sys

from aos_tool import toolio
from aos_tool.layer import platpath
from aos_tool.layer import platproc

SET = "set"              # `agent mail set --seen <id>`: mark a letter seen (tools do not import lib: agentmail.py has its own)
SEEN = "--seen"


def argv_of(op, a):
    """The arguments -> the argv and the stdin of the mail subcommand."""
    if op == "send":
        to = a.get("to")
        if to is not None and not platpath.is_abs(to):
            toolio.die("ArgumentsBad", "to must be an absolute path (the root of an agent)")
        if "re" in a and "re_id" in a:
            toolio.die("ArgumentsBad", "give re (a letter still in your mailbox) or re_id (one that is gone), not both")
        if "re_id" in a and to is None:
            toolio.die("ArgumentsBad", 're_id needs to as well: the root of the agent you answer (the "from:" line '
                       "mail_show printed)")
        if to is None and "re" not in a:
            toolio.die("ArgumentsBad", "give to (the root of an agent) or re (the number of a letter you got)")
        argv = ["send"] + (["--to", to] if to else []) + \
            (["--re", str(a["re"])] if "re" in a else []) + (["--keep"] if a.get("keep") else []) + ["-j"]
        body = dict(a.get("extra") or {})     # any other keys of the letter; send itself refuses id, from, at
        if "re_id" in a and "re" in body:
            toolio.die("ArgumentsBad", 'extra has "re" as well as re_id')
        body["title"] = a["title"]
        if "re_id" in a:                  # that letter is gone: --to sends it, and "re" goes in the JSON of -j
            body["re"] = a["re_id"]
        if a.get("text"):
            body["text"] = a["text"]
        if "topic" in a:                  # which matter it is about; when answering with re it is left out, the mailbox keeps the topic of that letter
            body["topic"] = a["topic"]
        return argv, json.dumps(body, ensure_ascii=False).encode()
    if op == "ls":
        return ["ls"] + (["-a"] if a.get("all") else []) + (["-n", str(a["n"])] if "n" in a else []) + \
            (["--new"] if a.get("new") else []) + (["--topic", a["topic"]] if "topic" in a else []), b""
    if a.get("seen"):                  # only marks it as seen: prints nothing, the letter stays, with or without keep
        return [SET, SEEN, str(a["n"])], b""
    return ["show"] + (["--keep"] if a.get("keep") else []) + [str(a["n"])], b""


def _aos():
    """The aos command: $AOS_HOME/bin/aos when it is executable, else aos on PATH, else None."""
    home = os.environ.get("AOS_HOME", "")
    if home:
        p = os.path.join(home, "bin", "aos")
        if os.path.isfile(p) and platproc.runnable(p):
            return p
    return shutil.which("aos")


def main(op, here):
    """Called by the .exec of mail_<op>; here = the tool's own folder."""
    toolio.start("mail_" + op)
    a = toolio.arguments(here)
    argv, data = argv_of(op, a)
    me = os.environ.get("AOS_AGENT_SELF", "")
    if not platpath.is_abs(me):
        toolio.die("SelfMissing", "AOS_AGENT_SELF is not set (an agent sets it when it runs its tools)")
    aos = _aos()
    if aos is None:
        toolio.die("AosMissing", "no aos: neither $AOS_HOME/bin/aos nor aos on PATH")
    try:
        p = subprocess.run(platproc.argv_of(aos, ["req", me, "agent", "mail"] + argv), input=data, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=120)
    except subprocess.TimeoutExpired:
        toolio.die("CallFailed", "timed out after 120 s")
    except OSError as e:
        toolio.die("CallFailed", "calling %s: %s" % (me, getattr(e, "strerror", None) or e))
    rc, out = p.returncode, p.stdout
    if rc in (126, 127):                       # aos itself could not reach the agent: its stderr line starts with "aos: "
        for line in p.stderr.decode("utf-8", "replace").splitlines():
            if line.startswith("aos: "):
                toolio.die("AgentDown", line[5:])
    if op == "send" and rc != 0 and "re" in a and b"no received letter" in out:
        out = out.rstrip(b"\n") + (b'\nmail_send: a letter read without keep is gone: to answer it, give "to" (its "from:" '
                                   b'line) and "re_id" (its "id:" line), as mail_show printed them, instead of "re"\n')
    if op == "ls" and rc == 0 and not out.strip():
        out = b"[no letters]\n"                   # mail ls prints nothing for an empty mailbox; one line, so that the model does not think it did not run
    if op == "show" and rc == 0 and a.get("seen") and not out.strip():
        out = ("[letter %s marked as seen]\n" % a["n"]).encode()
    sys.stdout.buffer.write(out + p.stderr)
    sys.stdout.flush()
    sys.exit(rc)
