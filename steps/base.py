"""base.py: what the programs of the steps share: a fresh aos tree, a request to an aos node, one model call, errors that never print a line of the log."""
import datetime, glob, json, os, re, shutil, subprocess, sys, threading, time
CALL, SKIP, UNSURE = "CALL", "SKIP", "UNSURE"
HERE = os.path.dirname(os.path.realpath(__file__))
AOS = os.environ["AOS_HOME"] + "/bin/aos"

class Failed(Exception): pass
def quietly(kind, x, tb, *_):
    """An error may carry a line of the log: print its type and place only, and stop."""
    while tb and tb.tb_next: tb = tb.tb_next
    print(f"error: {x}" if kind is Failed else f"error: {kind.__name__} in {tb.tb_frame.f_code.co_name}, line {tb.tb_lineno}", file=sys.stderr, flush=True); os._exit(1)
sys.excepthook = quietly; threading.excepthook = lambda a: quietly(*a)

def req(*a, stdin=""):
    p = subprocess.run([AOS, "req", *a], input=stdin, capture_output=True, text=True, errors="replace")
    return p.returncode, (p.stdout or p.stderr).strip()
def must(*a, stdin=""):
    rc, out = req(*a, stdin=stdin)
    if rc: raise Failed(f"aos req {a[0].rsplit('/', 1)[-1]} {' '.join(a[1:3])}: exit {rc}" + (" (is the model server still there? the tree: steps/run stop)" if a[1] == "llm" else ""))
    return out
def rows(text): return [json.loads(l) for l in text.split("\n") if l.startswith("{")]
def away(i): return datetime.datetime.fromisoformat((i.get("later") or "2000-01-01T00:00:00Z").replace("Z", "+00:00")).timestamp() > time.time()
def asks(user): return [i for i in rows(must(user, "attention", "ls", "-j")) if i["type"] == "ask"]
def front(user):
    """What is in front of the person now and wants an answer: not what is put off, not a notice."""
    return [i for i in asks(user) if not away(i)]
def in_line(ledger):
    """The titles that wait at the door for a place, from what the door wrote down."""
    did = {r["title"]: r["did"] for r in rows(open(ledger).read())} if os.path.exists(ledger) else {}
    return [t for t, d in did.items() if d in ("line", "set back")]
def word(t, ws, other):
    f = [w for w in ws if re.search(r"\b" + w + r"\b", t.upper())]; return f[0] if len(f) == 1 else other
def lines(e): return f"Program: {e['who']}\nFirst line: {e['first']}\nLast line: {e['last']}\n"

def model(node, role, said, heat=0, most=12):
    """One model call at the shared node, under the caller's name; three tries, for a server that fails for a moment. -> the answer"""
    for wait in (1, 5, None):
        try: return call(node, role, said, heat, most)
        except Failed:
            if wait is None: raise
            time.sleep(wait)
def call(node, role, said, heat, most):
    return (json.loads(must(node, "llm", "call", "--model", "local", "--temperature", str(heat), "--max-tokens", str(most), "--effort", "none", "--from", role,
                            stdin=json.dumps({"history": said if isinstance(said, list) else [{"role": "user", "text": said}]}))).get("text") or "").strip()

def unanswered(h):
    """How many letters of an own log still wait for the person, in front of them or in line; read from the files, so also when the tree is closed."""
    try:
        if not json.load(open(h + "/what.json")).get("own"): return 0
    except (OSError, ValueError): return 0
    items = [json.load(open(p)) for p in glob.glob(h + "/tree/kernel/procs/user/attention/items/*.json")]
    return sum(i["type"] == "ask" and i["state"] == "queued" for i in items) + len(in_line(h + "/door.jsonl"))

def fresh(name, url, keep=False):
    """A new tree in $QUIET_LOG (keep: the one there, started again if it was stopped), with its model node and its user node."""
    h = os.environ["QUIET_LOG"]; tree = h + "/tree"; user = tree + "/kernel/procs/user"; keep = keep and os.path.isdir(tree)
    os.makedirs(h, mode=0o700, exist_ok=True)
    if os.path.exists(tree) and not keep:
        if not req(tree, "state")[0]:
            subprocess.run([os.environ["AOS_HOME"] + "/bin/aos-shutdown", tree], capture_output=True)
            if not req(tree, "state")[0]: raise Failed(f"the old tree in {tree} does not close")
        for x in ("tree", "role-src", "model-src"): shutil.rmtree(f"{h}/{x}", ignore_errors=True)
    if not keep:
        for x in ("model.json", "door.jsonl", "door.jsonl.trace", "said.jsonl", "missed", "done"):
            if os.path.exists(f"{h}/{x}"): os.remove(f"{h}/{x}")
    p = subprocess.run([sys.executable, HERE + "/../quiet-log", "start", "--model", name, "--url", url], capture_output=True, text=True, errors="replace")
    if p.returncode: raise Failed(((p.stderr or p.stdout).strip().split("\n") or ["quiet-log start failed"])[-1])
    with open(user + "/attention/limits.json", "w") as f: f.write("[]\n")       # quiet-log forbids asks at the user node; here the agents ask
    if not keep:                                                               # else the hook would take the very first letters for old ones
        subprocess.run([os.environ["AOS_HOME"] + "/lib/agent/butler/mail_copy", "--mark-seen", user], capture_output=True, check=True)
