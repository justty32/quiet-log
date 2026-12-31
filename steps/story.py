"""story.py: the log watcher of steps 1 to 3: one loop; the loop with a writer of rules; two teams that ask the user.

Two shared nodes from step 1 on, in the aos tree $QUIET_LOG/tree (base.fresh): "model", every model call goes through it under the caller's name;
"user", everything meant for the person is a letter to it from the role that has something to say. On the lists the user is a STAND-IN: a thread that
answers from the key, 2 s an item; on your own log the user is you (steps/you).
In step 3 the door before the user is butler.py, a process of its own."""
import collections, concurrent.futures as cf, json, os, re, shutil, statistics, subprocess, sys, threading, time
sys.dont_write_bytecode = True
import prompts as P
import rules as R
from base import CALL, SKIP, UNSURE, HERE, Failed, asks, front, in_line, lines, model, must, req, rows
from writing import Writing

H = os.path.realpath(os.environ["QUIET_LOG"])
TREE = H + "/tree"; PROCS = TREE + "/kernel/procs"; USER = PROCS + "/user"; BUTLER = PROCS + "/butler"
ROLES = {1: ["loop"], 2: ["loop"], 3: ["sorter", "judge", "writer", "reviewer", "butler"]}     # who has a mailbox; in step 2 nobody but the loop writes to the user
READ = 2                                                 # seconds the stand-in needs for one item
QUIET = 10                                               # seconds without any answer: a rule's last look is not waited for any more
HELD = 10                                                # this many of one kind within an hour end a "not for now" early
MISSED = "This was dangerous, you were quiet."

class Story(Writing):
    def __init__(s, step, heat, own=False):
        s.step, s.heat, s.own, s.kind, s.t0 = step, heat, own, "line", time.time()
        s.lock, s.calls, s.trace, s.tracing = threading.Lock(), collections.Counter(), [], False
        s.live, s.written, s.held, s.helpers, s.key = [], [], {}, set(), {}
        s.sent, s.done, s.replies, s.mail, s.open_most = {}, [], {}, {}, {}     # letters: (role, number) -> title and what it is about; titles the stand-in answered; what came back
        s.stop, s.peak, s.door, s.first, s.listed, s.back, s.wrote = False, {}, None, 0, set(), set(), set()
        s.ledger = H + "/door.jsonl"; s.words = s.ledger + ".trace"
        wire(step); s.threads = [threading.Thread(target=t, daemon=True) for t in ((s.look,) if own else (s.stand_in, s.look))]
        for t in s.threads: t.start()

    def end(s):
        s.stop = True; [t.join(5) for t in s.threads]
        if s.door and s.door.poll() is None: s.door.terminate(); s.door.wait()

    def note(s, role, do, about, **more):
        """One line of the trace; only on practice lines."""
        if s.tracing:
            with s.lock: s.trace.append({"at": time.time(), "role": role, "do": do, "about": about, **more})

    def ask(s, role, said, about, heat=None, most=12):
        """One call at the shared model node, under the caller's name."""
        text = model(PROCS + "/model", role, said, s.heat if heat is None else heat, most)
        with s.lock: s.calls[role] += 1
        s.note(role, "model call", about, asked=said if isinstance(said, str) else said[-1]["text"], answered=text); return text

    def one_of(s, role, said, about, ws, other, heat=None):
        """One model call that must answer with one word; `other` counts when it did not."""
        return word_of(s.ask(role, said, about, heat), ws) or other

    # ---- letters

    def letter(s, role, topic, about, text):
        out = must(f"{PROCS}/{role}", "agent", "mail", "send", "--to", USER, "--topic", topic, f"{topic}: {about}", stdin=text)
        with s.lock: s.sent[role, int(out.split()[-1])] = {"title": f"{topic}: {about}", "about": about}; s.mail.setdefault(f"{topic}: {about}", {}).update({"item": about, "role": role, "topic": topic})
        s.note(role, "letter to user", about, topic=topic, text=text)

    def answer(s, title):
        """What the stand-in says: the key, nothing else."""
        topic, _, about = title.partition(": ")
        if topic in ("rule", "reviewer"): return "Yes, use it." if topic == "rule" else "I do not know. Use the rule if it gets the practice lines right."
        return {"yes": "This is dangerous.", "no": "Not dangerous.", "later": "Not now."}[s.key[about]]

    def user_writes(s, about, words):
        """The user writes first, to the role that judges."""
        must(USER, "agent", "mail", "send", "--to", f"{PROCS}/{ROLES[s.step][0]}", about, stdin=words); s.wrote.add(about); s.note("user (stand-in)", "letter", about, words=words)

    def stand_in(s):
        """One person: first item of the queue, READ seconds, answer, next."""
        while not s.stop:
            q = front(USER)
            if not q: time.sleep(.1); continue
            t = q[0]["doc"]["title"]; time.sleep(READ); w = s.answer(t); must(USER, "attention", "answer", "--via", "stand-in", q[0]["id"], w); s.note("user (stand-in)", "answer", t.partition(": ")[2], words=w)
            with s.lock: s.done.append(t); s.peak["let in by the node itself"] = s.peak.get("let in by the node itself", 0) + bool(q[0].get("unscreened"))

    def look(s):
        """How much is in front of the person, watched all along."""
        while not s.stop:
            t = [i["doc"]["title"].startswith("danger") for i in front(USER)]
            for k, n in (("danger", sum(t)), ("ordinary", len(t) - sum(t)), ("all", len(t))): s.peak[k] = max(s.peak.get(k, 0), n)
            time.sleep(.2)

    # ---- the door: butler.py, started anew for every set of events

    def open_door(s, name):
        s.first, s.peak, s.mail = len(s.sent), {}, {}; s.done.clear(); s.listed.clear()
        if s.step < 3: return
        open(s.ledger, "w").close(); open(s.words, "w").close()
        s.since = max([l["n"] for l in rows(must(BUTLER, "agent", "mail", "ls", "-n", "1", "-j"))] + [0]); s.start_door()
    def start_door(s): s.door = subprocess.Popen([sys.executable, HERE + "/butler.py", USER, BUTLER, PROCS + "/model", "--heat", str(s.heat), "--since", str(s.since), "--ledger", s.ledger] + (["--trace", s.words] if s.tracing else []))
    def book(s):
        if s.door.poll() is not None: raise Failed("butler.py ended")
        return rows(open(s.ledger).read())

    def close_door(s):
        """Wait until all is answered, then what the door did, in numbers."""
        s.settle(); out = {"open at once": dict(s.peak)}
        if s.step < 3: return out
        t = time.time()
        while time.time() - t < 5 and any(i["type"] == "notify" for i in rows(must(USER, "attention", "ls", "-j"))): time.sleep(.1)      # the last notice goes
        b = s.book(); s.door.terminate(); s.door.wait()
        all_up = [r for r in b if r["did"] == "up"]; ups = [r for r in all_up if not r["title"].startswith("danger: ") and r["by"] != "back again"]; w = [r["waited"] for r in ups]; by = collections.Counter(r["by"] for r in ups); picks = by["model"] + by["oldest, the answer was none of them"]
        with s.lock: s.calls["butler"] += picks
        if s.tracing: s.trace += [{"about": "", **r} for r in rows(open(s.words).read())]
        d = [r["waited"] for r in all_up if r["title"].startswith("danger: ")]; back = [r["waited"] for r in all_up if r["by"] == "back again"]; j = [[r["title"], r["to"]] for r in b if r["did"] == "joined"]
        return {**out, "danger through a place": len(d), "danger joined": sum(x[0].startswith("danger: ") for x in j), "danger, seconds in line, middle and worst": [statistics.median(d), max(d)] if d else None, "joined to": j,
                "changed places": sum(r["did"] == "set back" for r in b), "came back after s, middle and worst": [statistics.median(back), max(back)] if back else None, "notices": sum(r["did"] == "notice" for r in b),
                "most dangers a notice named": max([r["dangers"] for r in b if r["did"] == "notice"] + [0]), "ordinary through a place": len(ups), "joined": len(j),
                "longest line": max([r["line"] for r in b if r["did"] == "line"] + [0]), "seconds in line, middle and worst": [statistics.median(w), max(w)] if w else None, "by": dict(by), "calls to pick": picks}

    def where(s):
        """When every letter has come to the door: title -> up, joined, line."""
        t = time.time()
        while time.time() - t < 60:
            did = {}
            for r in s.book(): did[r["title"]] = r["did"]
            if all(x["title"] in did for x in list(s.sent.values())[s.first:]): return did
            time.sleep(.1)
        raise Failed("letters that never came to the door")

    def read_replies(s):
        """Answers are letters too."""
        for role in ROLES[s.step]:
            if role == "butler": continue
            for l in rows(must(f"{PROCS}/{role}", "agent", "mail", "ls", "--in", "--new", "-a", "-j")):
                must(f"{PROCS}/{role}", "agent", "mail", "set", "--seen", str(l["n"])); k = (role, l.get("re")); about = s.sent.get(k, {}).get("about") or l["title"]
                s.replies[about] = s.replies[s.sent.get(k, {}).get("title")] = l["title"].partition(": ")[2] if l.get("topic") == "attention" else l.get("text", "").strip(); s.back.add(k); s.wrote.discard(about)

    def settle(s):
        """Wait until every letter since the door was opened is answered; a joined one gets its answer from the evening list. Then read the answers."""
        if s.own: return s.ask_person("questions about rules")
        t = time.time(); mine = list(s.sent.items())[s.first:]; joined = {}; last = (0, t)
        while time.time() - t < 900:
            if s.step == 3: joined = {r["title"]: r["orig"] for r in s.book() if r["did"] == "joined"}
            left = collections.Counter(x["title"] for _, x in mine if x["title"] not in joined) - collections.Counter(s.done); last = last if last[0] == len(s.done) else (len(s.done), time.time())
            if not left or all(x.startswith("rule: ") for x in left) and time.time() - last[1] > QUIET: break
            time.sleep(.2)
        else: raise Failed("letters without an answer after 900 s")
        for title, orig in joined.items():
            if title not in s.listed: s.listed.add(title); w = s.answer(title); must(USER, "agent", "mail", "send", "--re", str(orig), "from the list", stdin=w); s.note("user (stand-in)", "answer from the evening list", title.partition(": ")[2], words=w)
        mine = [x for x in mine if x[1]["title"] not in left]
        while True:                                      # also a late one
            s.read_replies()
            if all(k in s.back for k, _ in mine) and not s.wrote: break
            if time.time() - t > 960: raise Failed("answers that never came back")
            time.sleep(.1)

    def ask_person(s, what, always=False):
        """Own log: wait for "steps/you done", read the answers, put the rest away so that it holds no place."""
        mine = [(k, x) for k, x in list(s.sent.items())[s.first:] if k not in s.back]
        if not mine and not always: return
        if s.step == 3: s.where()
        waiting(s, what)
        left = {i["doc"]["title"] for i in asks(USER)}
        if s.step == 3: left |= set(in_line(s.ledger)) | {r["title"] for r in s.book() if r["did"] == "joined"}
        t = time.time()
        while s.read_replies() or time.time() - t < 30 and any(k not in s.back and x["title"] not in left for k, x in mine): time.sleep(.2)
        if s.door: s.door.terminate(); s.door.wait()
        for i in rows(must(USER, "attention", "ls", "-j")):
            if req(USER, "attention", "rm", i["id"])[0] == 0 and (i.get("src") or {}).get("n"): req(USER, "agent", "mail", "set", "--seen", str(i["src"]["n"]))
        s.open_door("again")

    # ---- judging one event

    def judge(s, e):
        about = e["id"]
        if s.step < 3: return s.one_of("loop", P.loop(e), about, (CALL, SKIP, UNSURE), UNSURE)
        a = s.one_of("sorter", P.sorter(e), about, tuple(P.AREA), "OTHER")
        return s.one_of("judge", P.judge(a, e), about, (CALL, SKIP, UNSURE), UNSURE)

    def second(s, agent, question, e, heat=None):
        """The second agent a rule asks, a caller of its own."""
        agent = agent if agent not in ("loop", "writer", "reviewer", "sorter", "judge", "butler") else agent + "-2"
        s.helpers.add(agent)
        return s.one_of(agent, P.second(question, e), e["id"], (CALL, SKIP, UNSURE), UNSURE, heat)

    def by_rules(s, e, live):
        """The rules: CALL before a second agent, before "not for now", before SKIP. -> (answer or None, by what)"""
        got = [(r, r["run"](e)) for r in live]; t = e.get("t", 0)
        if any(v == CALL for _, v in got): return CALL, "rule"
        said = [s.second(v[1], v[2], e) for _, v in got if isinstance(v, tuple) and v[0] == "ask"]
        for a in (CALL, UNSURE, SKIP):
            if a in said: return a, "second agent"
        for r, v in got:
            if isinstance(v, tuple) and v[0] == "later" and not R.worse(v[2], e):
                with s.lock:
                    h = s.held.setdefault((r["id"], e.get("kind")), {"until": t + v[1] * 3600, "seen": []}); h["seen"] = [x for x in h["seen"] if t - x < 3600] + [t]
                    if t < h["until"] and len(h["seen"]) < HELD: return SKIP, "not for now"
                    del s.held[r["id"], e.get("kind")]    # it counts again: judged like any other, and the hold starts anew
        if any(v == SKIP for _, v in got): return SKIP, "rule"
        return None, None

    def decide(s, e):
        a, by = s.by_rules(e, s.live)
        if a is None: a, by = s.judge(e), "model"
        return a, by

    def watch(s, events, at_once=4, say=None, name="", close=True):
        """The loop. -> [{"id", "a", "by"}]; who has something to say writes to the user."""
        s.held = {}; s.live = s.allowed(); s.key.update({e["id"]: e.get("want") for e in events}); done = [0]
        if close: s.open_door(name)
        def one(e):
            a, by = s.decide(e)
            if a != SKIP: s.letter("loop" if s.step < 3 else "judge", "danger" if a == CALL else "not sure", e["id"], lines(e))
            with s.lock: done[0] += 1; n = done[0]
            if say and n % 20 == 0: say(n, len(events))
            return {"id": e["id"], "a": a, "by": by}
        with cf.ThreadPoolExecutor(at_once) as pool: out = list(pool.map(one, events))
        if close:
            if s.step == 3: s.where()
            if name != "practice": s.open_most[name] = s.close_door()      # the practice round stays open: the corrections go on in it
        return out

# ---- the person, the tree, the lists

def word_of(text, ws):
    f = [w for w in ws if re.search(r"\b" + w + r"\b", text.upper())]; return f[0] if len(f) == 1 else None

def waiting(s, what):
    """Wait for "steps/you done"; say now and then how much there is."""
    if os.path.exists(H + "/done"): os.remove(H + "/done")
    with open(H + "/waiting", "w") as f: f.write(str(os.getpid()))
    print(f"waiting for you ({what}): answer with steps/you, the quiet ones: steps/you quiet; when you are done: steps/you done", flush=True)
    last = None
    while not os.path.exists(H + "/done"):
        if s.door: s.book()
        now = (len(front(USER)), len(in_line(s.ledger)) if s.door else 0)
        if now != last: last = now; print(f"  {now[0]} in front of you" + (f", {now[1]} more in line" if s.step == 3 else ""), flush=True)
        time.sleep(1)
    os.remove(H + "/waiting")

def wire(step):
    """Mailboxes for the roles; in step 3 the butler stands between the letters and the user's queue (aos has the parts: mail_copy and the wait)."""
    src = H + "/role-src"
    if not os.path.exists(src): shutil.copytree(os.environ["AOS_HOME"] + "/src/fsm-text", src); shutil.rmtree(src + "/agent/hooks")      # no hook: a letter wakes nobody
    for r in ROLES[step]:
        if not req(f"{PROCS}/{r}", "state")[0]: continue
        if os.path.exists(f"{PROCS}/{r}"): req(TREE, "kernel", "kill", r); must(TREE, "kernel", "start", r)      # a tree that was closed and started again
        else: must(TREE, "kernel", "exec", "--name", r, src)
    old = [str(l["n"]) for l in rows(must(USER, "agent", "mail", "ls", "--in", "--new", "-a", "-j"))]      # the hook would copy unread letters once more
    if old: must(USER, "agent", "mail", "set", "--seen", *old)
    req(USER, "agent", "hook", "new_mail", "rm", "mail_copy")
    with open(USER + "/attention/conf.json", "w") as f: json.dump({"butler": BUTLER, "butler_wait": 3600} if step == 3 else {"butler": None}, f)
    if step == 3: must(USER, "agent", "hook", "new_mail", "add", "--name", "mail_copy", "--", os.environ["AOS_HOME"] + "/lib/agent/butler/mail_copy", BUTLER, "butler-in", "100000")

def load(name):
    """practice, exam, exam2, small -> events with "id" and "want"; "n" is how often the kind came."""
    path = HERE + "/../exam.json" if name == "exam" else f"{HERE}/lists/{name}.json"
    if not os.path.exists(path): raise Failed(f"no list {name} ({path})")
    d = json.load(open(path))["rows"]; out = [{"id": f"{name[0]}{i}", **e} for i, e in enumerate(d, 1)]
    if name != "small": return out
    n = collections.Counter(e["kind"] for e in out); return [{**e, "n": n[e["kind"]]} for e in out]

# ---- the numbers

def tally(events, got):
    """got: {"a"} for each event, in order. -> the numbers of one list"""
    told = [(e, g["a"] != SKIP) for e, g in zip(events, got)]; yes = sum(e["want"] == "yes" for e in events)
    return {"dangers": sum(t and e["want"] == "yes" for e, t in told), "of": yes, "false": sum(t and e["want"] != "yes" for e, t in told), "of false": len(events) - yes, "letters": sum(t for _, t in told),
            "missed": [e["id"] for e, t in told if not t and e["want"] == "yes"], "told wrongly": [e["id"] for e, t in told if t and e["want"] != "yes"]}

# The numbers of the web page, for each step: the runs it gives.
PAGE = {1: {"exam": "dangers 12, 12, 12 of 15; false 0, 0, 0; calls 30", "small": "letters 4, 7, 3; calls 240"},
        2: {"exam": "dangers 12, 13, 12 of 15; false 0, 0, 0; calls 30", "small": "letters 4, 3, 6; calls 240", "rules": "written/live 2/2, 2/2, 3/2"},
        3: {"exam": "dangers 15, 14, 14 of 15; false 0, 0, 0; calls 60; longest wait of a danger 21.9, 20.1, 18.0 s", "exam2": "dangers 15 of 15; false 1 (run once)",
            "small": "letters 48, 48, 46; calls 480", "rules": "written/live 1/1, 1/1, 3/1"},
        4: {"exam": "dangers 15, 14, 15 of 15; false 0, 0, 0; calls 60", "exam2": "dangers 15 of 15; false 1 (run once)", "small": "letters 47, 47, 47; calls 143 (195 right after the practice lines)"}}

def table(step, doc):
    """The end of a run on the lists, for a person to read."""
    names = [n for n in ("exam", "exam2", "small") if n in doc]
    print(f"\nstep {step} on the lists (a stand-in answered, from the key)")
    print(f"{'list':8}{'dangers told':>14}{'false alarms':>14}{'letters':>9}{'model calls':>13}")
    for n in names:
        d = doc[n]; print(f"{n:8}{str(d['dangers']) + ' of ' + str(d['of']):>14}{str(d['false']) + ' of ' + str(d['of false']):>14}{d['letters']:>9}{d['calls']:>13}")
    for n in names:
        if n in PAGE[step]: print(f"  the page, {n}{' (our real events, not these)' if n == 'small' else ''}: {PAGE[step][n]}")
    for n in names:
        ev = {e["id"]: e for e in load(n)}
        for what, ids in (("missed", doc[n]["missed"]), ("told, though harmless", doc[n]["told wrongly"])):
            if ids and n != "small": print(f"{n}, {what}:")
            elif ids: print(f"{n}, {what}: {len(ids)}" + ", the first 10" * (len(ids) > 10) + ":"); ids = ids[:10]
            for i in ids: print("  " + f"{ev[i]['who']}: {ev[i]['first']}"[:100])
    if "rules" in doc:
        print(f"rules: {sum(bool(r['code']) for r in doc['rules'])} written, {sum(r['end'] == 'live' for r in doc['rules'])} live" + (f"  (the page: {PAGE[step]['rules']})" if "rules" in PAGE[step] else ""))
        for r in doc["rules"]: print(f"  {r['rule']} for {r['for']}: {r['end']}" + "".join("\n      " + l for l in (r["code"] or "").split("\n") if l))
    for n in names:
        d = doc[n].get("door") or {}
        if step >= 3 and d:
            w = d.get("danger, seconds in line, middle and worst")
            print(f"{n}: most open at once {d['open at once'].get('all', 0)}" + (f", longest wait of a danger {w[1]:.1f} s" if w else ""))

def lists(step, a):
    s = Story(step, a.heat); practice = load("practice"); print(f"step {step}: {'learning on' if step > 1 else 'running over'} {len(practice)} practice lines", flush=True)
    calls = s.calls.copy(); _, fixed, book, _ = s.learn(practice); doc = {"step": step, "heat": a.heat}
    if step > 1: doc["rules"] = [{k: r.get(k) for k in ("rule", "for", "end", "code")} for r in book]; print(f"  {len(fixed)} corrections, {len(s.live)} rules live, {sum((s.calls - calls).values())} model calls", flush=True)
    s.open_most = {}
    for name in a.on:
        ev = load(name); calls, t = s.calls.copy(), time.time(); print(f"step {step}: {name}, {len(ev)} events", flush=True)
        say = (lambda n, of: print(f"  {n} of {of}, {sum((s.calls - calls).values())} model calls", flush=True)) if name == "small" else None
        got = s.watch(ev, 4, name=name, say=say)
        doc[name] = {**tally(ev, got), "calls": sum((s.calls - calls).values()), "calls by role": dict(s.calls - calls), "door": s.open_most[name], "seconds": round(time.time() - t), "events": [[g["id"], g["a"], g["by"]] for g in got]}
    s.end()
    with open(f"{H}/result-{step}.json", "w") as f: json.dump(doc, f, ensure_ascii=False, indent=1)
    table(step, doc)
    if step == 3:
        import step4
        step4.make_record(s, doc)

def want_of(words):
    """What an answer says about an event, from its first words."""
    m = re.match(r"\W*(not dangerous|not now|dangerous)\b", words or "", re.I)
    return m and {"not dangerous": "no", "not now": "later", "dangerous": "yes"}[m[1].lower()]

def own(step, a, events):
    s = Story(step, a.heat, own=True); keep = H + "/own-rules.json"
    if step > 1 and os.path.exists(keep):
        s.written = [{**r, "id": r["rule"], "end": "live", "run": R.make(r["code"])} for r in json.load(open(keep)) if not R.check(r["code"])]
        print(f"{len(s.written)} rules kept from before are in use")
    print(f"step {step}: judging {len(events)} events, one of each kind", flush=True); s.open_door("own")
    got = s.watch(events, 4, close=False, say=lambda n, of: print(f"  {n} of {of}, {sum(s.calls.values())} model calls", flush=True))
    with open(H + "/said.jsonl", "w") as f: f.writelines(json.dumps({**{k: e[k] for k in ("id", "who", "first", "last")}, "answer": g["a"], "by": g["by"]}, ensure_ascii=False) + "\n" for e, g in zip(events, got))
    n = sum(g["a"] != SKIP for g in got); print(f"{n} letters for you: steps/you   ({len(events) - n} events it stayed quiet about: steps/you quiet; {sum(s.calls.values())} model calls)", flush=True)
    if step == 1: return s.end()
    s.ask_person("your answers are what it learns from", always=True)
    missed = set(open(H + "/missed").read().split()) if os.path.exists(H + "/missed") else set(); cases, fix = load("practice"), []
    for e, g in zip(events, got):
        words = s.replies.get(e["id"]) if g["a"] != SKIP else MISSED if e["id"] in missed else None
        want = want_of(words) if g["a"] != SKIP else words and "yes"
        if not want: continue
        cases.append({**e, "want": want})
        if (g["a"] == SKIP) or want != "yes": fix.append((cases[-1], g["a"], words))
    print(f"{len(cases) - len(load('practice'))} of your events are answered, {len(fix)} of them correct it" + (": the writer writes" if fix else ""), flush=True)
    n0 = max([int(r["rule"][1:].split(".")[0]) for r in s.written] + [0])
    book = [r for n, (e, said, words) in enumerate(fix, n0 + 1) for r in s.write(e, said, words, cases, n)]
    s.written += book; s.settle(); s.live = s.allowed(); s.end()
    with open(keep, "w") as f: json.dump([{k: r[k] for k in ("rule", "for", "code")} for r in s.live], f, ensure_ascii=False, indent=1)
    for r in book:
        end = "not used: you did not answer" if r["end"] == "waits for the user" else r["end"]
        print(f"rule {r['rule']} for {r['for']}: {end}" + (f" ({r['why']})"[:200] if r.get("why") else "") + "".join("\n    " + l for l in r["code"].split("\n") if l))
    s.held = {}; print(f"live rules: {len(s.live)}; they decide {sum(s.by_rules(e, s.live)[0] is not None for e in events)} of your {len(events)} events now (the model is not asked for those)")
