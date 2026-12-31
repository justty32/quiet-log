"""start: the logic of the tool `start` (proto9/spec/agent/start-tool.md): an agent's own helpers, one job letter each, a report by reply, a clock.

One program, tool/base/start/.exec, four ways: the tool (arguments JSON on stdin, the settings as argv), `setup X [settings]`
and `unset X`, and `watch X P` / `seen X`, which its own timer and new_mail hook run. Everything goes through `aos req`.
State: X/agent/start/jobs.json, written whole under a lock (X/agent/start/lock)."""
import contextlib
import json
import os
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from aos_tool import req as aosreq, toolio
from aos_tool.layer import platfile, platpath

HOOK, TIMER = "start_seen", "start_watch"
MAX_OPEN, IDLE = 4, "15m"
TELLS = 3               # a job is told of at most this often
RING = (2, 300)         # s: the clock rings every idle/3, within these
ASK_TIMEOUT = 10        # s: a helper that does not answer in this time counts as idle
READY_WAIT = 30         # s: how long give waits for a helper just started to answer
GIVING_MAX = 300        # s: a "giving" mark older than this was left by a give that was killed (the longest give is under it)
WATCHED = ("open", "told")
NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")
DUR_RE = re.compile(r"^([1-9][0-9]*)([smhd]?)$")
MODES = ("setup", "unset", "watch", "seen")
USAGE = "usage: .exec setup|unset X, or as a tool: .exec [--src NAME=/abs/folder]... [--max N] [--idle D]"
LAST_LINES = ("Report when you are done by replying to this letter; only a reply counts as reported. With the mail_send "
              "tool: to = the from: line, re_id = the id: line of this letter. With a shell: `aos req $AOS_AGENT_SELF "
              "agent mail send --re <its number>` while you still have it, else `... mail send --to <from> --topic start:%s`.")


def usage(why):
    print("start: error: %s\n%s" % (why, USAGE), flush=True)
    sys.exit(2)


def refuse(why):
    print("start: %s" % why, flush=True)
    sys.exit(1)


def seconds(word):
    m = DUR_RE.match(word)
    return int(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)] if m else None


def settings(words):
    """-> {"src": {name: folder}, "max": int, "idle": seconds} from the settings words; usage() when they are wrong."""
    out = {"src": {}, "max": MAX_OPEN, "idle": seconds(IDLE)}
    if len(words) % 2:
        usage("%s needs a value" % words[-1])
    for flag, value in zip(words[::2], words[1::2]):
        if flag == "--src":
            name, eq, path = value.partition("=")
            if not eq or not NAME_RE.match(name) or not platpath.is_abs(path):
                usage("--src takes NAME=/absolute/folder, not %r" % value)
            out["src"][name] = path
        elif flag == "--max" and re.match(r"^[1-9][0-9]*$", value):
            out["max"] = int(value)
        elif flag == "--idle" and seconds(value):
            out["idle"] = seconds(value)
        else:
            usage("bad setting %s %s" % (flag, value))
    return out


def req(x, *words, stdin="", timeout=60):
    """aosreq.run as (exit code, what it printed), for the calls here that go on after a failure; 124: no answer in time."""
    try:
        return 0, aosreq.run(x, *words, stdin=stdin, timeout=timeout).strip()
    except aosreq.ReqError as e:
        return 124 if e.code is None else e.code, e.text


def kernel_ls(x):
    """-> ({id: entry}, "") or (None, why): the procs under X."""
    try:
        return aosreq.ls(x), ""
    except aosreq.NotDone as e:
        return None, e.text if e.code != 0 else str(e)


class Jobs(dict):
    """The records by name; save() writes them now."""


@contextlib.contextmanager
def jobs_of(x):
    """X/agent/start/jobs.json under the lock: yields the Jobs, writes them back (temp + rename) when changed."""
    d = os.path.join(x, "agent", "start")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "jobs.json")
    with platfile.lock(os.path.join(d, "lock"), mode=0o666):
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            jobs = json.loads(text)
        except FileNotFoundError:
            text, jobs = "{}", {}
        except (OSError, ValueError) as e:
            refuse("cannot read %s (%s); look at it, or move it away" % (path, e))

        jobs = Jobs(jobs)

        def save():
            nonlocal text
            new = json.dumps(jobs, ensure_ascii=False, indent=1)
            if new != text:
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    f.write(new)
                platfile.replace(path + ".tmp", path)
                text = new
        jobs.save = save
        try:
            yield jobs
        finally:
            save()      # also when the block refuses: what it did before is true


def helper_root(x, name):
    return os.path.join(x, "kernel", "procs", name)


def being_given(rec):
    return bool(rec) and time.time() - rec.get("giving", 0) < GIVING_MAX


def now_iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def span(s):
    return "%d min" % (s // 60) if s >= 60 and s % 60 == 0 else "%d s" % s


# ---- setup, unset, and what give also makes sure of

def our_tool(x, here):
    """-> (True: the tool "start" on X is this one, False: another, None: none; the words it was added with)."""
    rc, out = req(x, "agent", "tools", "get", "start")
    if rc:
        return None, []
    with open(os.path.join(here, "tooldef.json"), encoding="utf-8") as f:
        mine = json.load(f)
    try:
        got = json.loads(out)
        return got.get("inputSchema") == mine["inputSchema"], got.get("argv", [])
    except (ValueError, AttributeError):
        return False, []


def need(x, *words, stdin=""):
    rc, out = req(x, *words, stdin=stdin)
    if rc:
        refuse("`aos req %s %s` failed (exit %d): %s" % (x, " ".join(words), rc, out))
    return out


def ensure_hook(x, exe):
    want = "%s seen %s" % (exe, x)
    rows = [line.split("\t") for line in need(x, "agent", "hook", "new_mail", "ls").splitlines()]
    have = [r[2] for r in rows if len(r) > 2 and r[0] == HOOK]
    if have != [want]:
        if have:
            need(x, "agent", "hook", "new_mail", "rm", HOOK)
        need(x, "agent", "hook", "new_mail", "add", "--name", HOOK, "--", exe, "seen", x)


def timers(x):
    out = {}
    for line in need(x, "agent", "timer", "ls", "-j").splitlines():
        try:
            t = json.loads(line)
            out[t["name"]] = t
        except (ValueError, KeyError, TypeError):
            pass
    return out


def ensure_timer(x, exe, idle):
    period = str(max(RING[0], min(RING[1], idle // 3)))
    have = timers(x).get(TIMER)
    if have is None or have.get("argv") != ["watch", x, period]:
        if have is not None:
            need(x, "agent", "timer", "rm", TIMER)
        need(x, "agent", "timer", "add", "--name", TIMER, "--every", period + "s", "--missed", "skip", "--",
             exe, "watch", x, period)


def drop_timer(x):
    if TIMER in timers(x):
        req(x, "agent", "timer", "rm", TIMER)


def setup(here, x, words):
    settings(words)
    exe = os.path.join(here, ".exec")
    need(x, "ext", "add", "kernel")
    mine, argv = our_tool(x, here)
    if mine is False:
        refuse("%s has another tool named start, or this one as an older install added it; `aos req %s agent tools rm "
               "start`, then setup again" % (x, x))
    if not mine or argv != words:
        req(x, "agent", "tools", "rm", "start")       # none, or one that cannot be read, or other settings
        need(x, "agent", "tools", "add", "--", exe, *words)
    ensure_hook(x, exe)
    print("start is set up on %s" % x)


def unset(here, x):
    mine, _ = our_tool(x, here)
    if mine:
        need(x, "agent", "tools", "rm", "start")
    rows = need(x, "agent", "hook", "new_mail", "ls").splitlines()
    if any(r.split("\t")[0] == HOOK for r in rows):
        need(x, "agent", "hook", "new_mail", "rm", HOOK)
    drop_timer(x)
    print("start is taken off %s. Not put back: the extension kernel stays on; helpers under it and %s stay."
          % (x, os.path.join(x, "agent", "start")))


# ---- the tool

def one_line(a, key):
    v = a.get(key)
    if not isinstance(v, str) or not v.strip() or any(unicodedata.category(c) == "Cc" for c in v):
        usage("give needs %s, one line" % key)
    return v


def wait_ready(h):
    end = time.monotonic() + READY_WAIT
    while True:
        rc, out = req(h, "agent", "status", timeout=ASK_TIMEOUT)
        if rc == 0:
            return
        if time.monotonic() >= end:
            refuse("%s does not answer `agent status` in %d s (%s); nothing was given to it" % (h, READY_WAIT, out))
        time.sleep(0.1)


def record(h, src, standing, idle, **more):
    rec = {"job": 0, "root": os.path.realpath(h), "src": src, "given": now_iso(), "idle": idle, "state": "nojob",
           "told": 0, "calls": None, "idle_since": None, "reported": None, "standing": standing}
    rec.update(more)
    return rec


def give(here, x, st, a):
    name, title = a.get("name", ""), one_line(a, "title")
    if not NAME_RE.match(name):
        usage("give needs name: letters, digits, _ - . (not starting with - or .), at most 64")
    src, exe, h = a.get("src"), os.path.join(here, ".exec"), helper_root(x, name)
    ensure_hook(x, exe)                 # before the letter: a quick reply must find it
    mark = time.time()                  # "giving": this give's; the lock is not held while the helper gets ready
    with jobs_of(x) as jobs:
        listed, why = kernel_ls(x)
        if listed is None:
            refuse("cannot list your procs (%s); was `setup` run?" % why)
        rec = jobs.get(name)
        if being_given(rec):
            refuse("%s is being given a job; try again when that has ended" % name)
        if name not in listed:
            if src is None or src not in st["src"]:
                refuse("a new helper needs src, one of: %s" % (", ".join(st["src"]) or "(none: no --src was set, so "
                                                                 "nothing may be started)"))
            count = sorted(n for n, r in jobs.items()
                           if not r["standing"] and n != name and (n in listed or being_given(r)))
            if len(count) >= st["max"]:
                refuse("already %d helpers (--max %d): %s; take one first" % (len(count), st["max"], ", ".join(count)))
            cwd = os.path.abspath(a["cwd"]) if a.get("cwd") else need(x, "cwd")
            standing = False
            jobs[name] = record(h, src, standing, st["idle"], giving=mark)
            jobs.save()                 # before the exec: whatever happens next, the proc has its record
            rc, out = req(x, "kernel", "exec", "--name", name, "--log", "log.txt", "--cwd", cwd, st["src"][src])
            if rc:
                after, _ = kernel_ls(x)
                if after is not None and name not in after:     # a call that only timed out may have started it
                    del jobs[name]
                refuse("%s was not started (exit %d): %s" % (name, rc, out))
        else:
            if src is not None or a.get("cwd"):
                refuse("%s is there already: give it the job without src and cwd" % name)
            if rec and rec["state"] in WATCHED:
                refuse("%s still has job %d open (%s); write to it with mail_send, or take it with force first"
                       % (name, rec["job"], rec["state"]))
            standing, src = (rec["standing"], rec["src"]) if rec else (True, None)
            jobs[name] = dict(rec or record(h, src, standing, st["idle"]), giving=mark)
            jobs.save()
    try:
        if name in listed:
            verb = {"stopped": "start", "sleeping": "wake"}.get(listed[name].get("status"))
            if verb:
                need(x, "kernel", verb, name)
        wait_ready(h)
        with jobs_of(x) as jobs:        # held over the send: a quick reply waits until the job is written
            rc, out = req(x, "agent", "mail", "send", "--to", h, "--keep", "--topic", "start:" + name, "--", title,
                          stdin="%s\n\n---\n%s" % (a.get("text", ""), LAST_LINES % name))
            try:
                job = int(out.splitlines()[-1]) if rc == 0 else 0
            except (ValueError, IndexError):
                job = 0
            jobs[name] = record(h, src, standing, st["idle"], job=job, state="open" if rc == 0 else "nojob")
            if rc:
                refuse("%s is there, but the job letter was not sent (%s); give again" % (name, out))
            ensure_timer(x, exe, st["idle"])
    finally:
        with jobs_of(x) as jobs:        # a refusal above: the record stays, the mark goes
            if jobs.get(name, {}).get("giving") == mark:
                del jobs[name]["giving"]
    print("gave %s job %d" % (name, job))


def take(x, a):
    name = a.get("name", "")
    with jobs_of(x) as jobs:
        rec = jobs.get(name)
        if rec is None:
            refuse("no job of yours is named %r (op ls lists them)" % name)
        if being_given(rec):
            refuse("%s is being given a job; try again when that has ended" % name)
        if rec["state"] != "reported" and not a.get("force"):
            refuse("%s has not reported on job %d (%s); force: true takes it anyway and keeps its folder"
                   % (name, rec["job"], rec["state"]))
        listed, why = kernel_ls(x)
        if listed is None:
            refuse("cannot list your procs (%s)" % why)
        if rec["standing"]:
            said = "closed job %d; %s stays (it was there before)" % (rec["job"], name)
        elif name not in listed:
            said = "closed job %d; %s was gone already" % (rec["job"], name)
        elif a.get("keep") or rec["state"] != "reported":
            taken = os.path.join(x, "agent", "start", "taken")
            os.makedirs(taken, exist_ok=True)
            dest, i = os.path.join(taken, "%s-%d" % (name, rec["job"])), 1
            while os.path.lexists(dest):
                i += 1
                dest = os.path.join(taken, "%s-%d-%d" % (name, rec["job"], i))
            req(x, "kernel", "kill", name)          # stopped already is fine; rm --mv says if it still runs
            need(x, "kernel", "rm", "--mv", dest, name)
            said = "took %s; its folder is kept at %s" % (name, dest)
        else:
            need(x, "kernel", "rm", "--kill", name)
            said = "took %s; it is removed" % name
        del jobs[name]
        if not any(r["state"] in WATCHED for r in jobs.values()):
            drop_timer(x)
    print(said)


def ls(x):
    with jobs_of(x) as jobs:
        for name, r in jobs.items():
            print("%s\t%s\tjob %d\t%s" % (name, r["state"], r["job"], r["reported"] or r["given"]))
        if not jobs:
            print("no jobs")


# ---- the hook and the timer

def seen(x, event):
    """The new_mail hook: a reply to a job letter (or, with no "re", its topic) from that helper is its report."""
    with jobs_of(x) as jobs:
        # "unread": told again at a start, e.g. one whose hook was cut off; with no "re" only a letter numbered after the job
        for l in (event.get("letters") or []) + (event.get("unread") or []):
            for name, r in jobs.items():
                if r["state"] not in WATCHED or os.path.realpath(str(l.get("from"))) != r["root"]:
                    continue
                if str(l["re"]) == str(r["job"]) if l.get("re") is not None else \
                        l.get("topic") == "start:" + name and l.get("n", 0) > r["job"]:
                    r["state"], r["reported"] = "reported", now_iso()


def look(h):
    """-> (the text of `agent status`, or why there is none; busy; the number of model calls or None)."""
    rc, text = req(h, "agent", "status", timeout=ASK_TIMEOUT)
    busy = rc == 0 and text.split("\n")[0] == "busy"
    text = text if rc == 0 else "(no answer)"
    rc2, out = req(h, "agent", "tokens", "-j", timeout=ASK_TIMEOUT)
    try:
        calls = json.loads(out)["total"]["calls"] if rc2 == 0 else None
    except (ValueError, KeyError, TypeError):
        calls = None
    return text, busy, calls


def tell(x, name, r, what, entry, text):
    r_told = r["told"] + 1
    title = "start: %s %s, no report on job %d" % (name, what, r["job"])
    body = "agent status of %s:\n%s\n\nproc: %s%s" % (
        r["root"], text, entry.get("status"), ", exit %s" % entry["exit"] if "exit" in entry else "")
    if r_told >= TELLS:
        body += "\n\nThis is the last time you are told about job %d." % r["job"]
    rc, _ = req(x, "agent", "mail", "send", "--to", x, "--topic", "start:" + name, "--", title, stdin=body)
    if rc == 0:
        r["told"], r["state"] = r_told, "told"


def watch(x):
    with jobs_of(x) as jobs:
        open_ = {n: dict(r) for n, r in jobs.items() if r["state"] in WATCHED}
        if not open_:
            return drop_timer(x)
    listed, why = kernel_ls(x)
    if listed is None:
        return print(why, file=sys.stderr)
    running = [n for n in open_ if listed.get(n, {}).get("status") == "running"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        looked = dict(zip(running, pool.map(lambda n: look(open_[n]["root"]), running)))
    with jobs_of(x) as jobs:
        for name, was in open_.items():
            r = jobs.get(name)
            if r is None or r["job"] != was["job"] or r["state"] not in WATCHED:
                continue                # reported, taken or given anew meanwhile
            entry = listed.get(name)
            if entry is None:
                del jobs[name]          # removed by someone else: nothing to wait for
            elif entry.get("status") == "stopped":
                if r["state"] == "open" and r["told"] < TELLS:
                    tell(x, name, r, "stopped", entry, look(r["root"])[0])
            elif name in looked:
                text, busy, calls = looked[name]
                worked = calls is not None and r["calls"] is not None and calls != r["calls"]
                r["calls"] = calls if calls is not None else r["calls"]
                if busy or worked:
                    r["idle_since"], r["state"] = None, "open"
                    continue
                r["idle_since"] = r["idle_since"] or time.time()
                if r["state"] == "open" and r["told"] < TELLS and time.time() - r["idle_since"] >= r["idle"]:
                    tell(x, name, r, "idle " + span(r["idle"]), entry, text)
        if not any(r["state"] in WATCHED for r in jobs.values()):
            drop_timer(x)


def main(here, argv):
    toolio.start("start")
    mode = argv[0] if argv and argv[0] in MODES else None
    if mode is None and argv and argv[-1] == "tooldef":         # what `agent tools add -- .exec settings` asks
        settings(argv[:-1])
        with open(os.path.join(here, "tooldef.json"), encoding="utf-8") as f:
            sys.stdout.write(f.read())
        return
    if mode:
        if len(argv) < 2 or not platpath.is_abs(argv[1]):
            usage("%s needs X, an absolute path" % mode)
        x = os.path.realpath(argv[1])
        if mode == "setup":
            return setup(here, x, argv[2:])
        if mode == "unset":
            return unset(here, x)
        try:                            # the hook and the timer end with 0 whatever happens: a failed new_mail hook
            if mode == "seen":          # would have its letters announced again
                seen(x, json.load(sys.stdin))
            else:
                watch(x)
        except (Exception, SystemExit) as e:
            print("start %s: %s: %s" % (mode, type(e).__name__, e), file=sys.stderr)
        return
    st, a = settings(argv), toolio.arguments(here)
    me = os.environ.get("AOS_AGENT_SELF", "")
    if not platpath.is_abs(me):
        toolio.die("SelfMissing", "AOS_AGENT_SELF is not set (an agent sets it when it runs its tools)")
    x = os.path.realpath(me)
    if a["op"] == "give":
        give(here, x, st, a)
    elif a["op"] == "take":
        take(x, a)
    else:
        ls(x)
