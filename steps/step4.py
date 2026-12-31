#!/usr/bin/python3
"""step4.py: runs step 4's program in the place of the agents of step 3, makes the record folder a cloud AI reads, checks a program against that record.

The program is a file of its own (step4/watcher.py, or --program FILE), started as step4/contract.md says: "judge" for a set of events, "learn" after
the corrections. The door, the stand-in and the person are the same as in step 3. Model calls are counted at the model node, under the callers' names."""
import collections, json, os, shutil, subprocess, sys, time
sys.dont_write_bytecode = True
import story as S
import replay
from base import CALL, SKIP, UNSURE, HERE, Failed, asks, front, fresh, in_line, lines, must, req, rows

H = S.H; ROLES = ("sorter", "judge", "writer", "reviewer"); FIELDS = ("id", "who", "first", "last", "n", "kind", "t")
HELP = {"attention-main-user": "agent/attention/main-user", "attention-readme": "agent/attention/readme", "llm-kernel": "llm/kernel/main",
        "mail-main": "agent/mail/main/main", "mail-readme": "agent/mail/readme", "mail-send": "agent/mail/main/send", "proc-readme": "proc/readme",
        "req-readme": "base/req/readme", "spec-readme": "readme"}

def program_of(a): return a.program or HERE + "/step4/watcher.py"
def shown(path): return os.path.relpath(path, os.path.dirname(HERE)) if path.startswith(HERE) else path
def jsonl(path, events, keys):
    with open(path, "w") as f: f.writelines(json.dumps({k: e[k] for k in keys if k in e}, ensure_ascii=False) + "\n" for e in events)

class Run(S.Story):
    """Story with its door and its person; the judging and the writing are done by the program outside."""
    def __init__(s, program, heat, own=False):
        if not os.path.isfile(program): raise Failed(f"no program at {program}")
        s.program, s.bad, s.fix = program, [], []; super().__init__(3, heat, own); s.state = H + "/state"; s.user0 = s.last()

    def last(s): return max([l["n"] for l in rows(must(S.USER, "agent", "mail", "ls", "--in", "-n", "1", "-j"))] + [0])
    def by_role(s):
        got = rows(must(S.PROCS + "/model", "llm", "readings", "llm.tokens/v1"))
        return collections.Counter({json.loads(r["series"])[0]: r["value"]["calls"] for r in got})

    def letters(s):
        """Every letter the program has sent since the set was opened, read at the user node; what each one tells of."""
        for l in rows(must(S.USER, "agent", "mail", "ls", "--in", "-a", "-j")):
            role = l["from"].rsplit("/", 1)[-1]
            if l["n"] <= s.user0 or role not in ROLES or (role, l["id"]) in s.sent: continue
            about = l["title"].partition(": ")[2]
            told = [about] + [x for r in l.get("text", "").split("\n") if r.startswith("Events: ") for x in r[8:].split() if x != about]
            s.sent[role, l["id"]] = {"title": l["title"], "about": about, "n": l["n"], "told": told, "text": l.get("text", "")}
        return list(s.sent.items())[s.first:]

    # ---- the stand-in's side (on the lists)

    def answer(s, title):
        topic, _, about = title.partition(": ")
        if topic in ("rule", "reviewer") or about in s.key: return super().answer(title)
        n = about.lstrip("r").split(".")[0]                # a question of the writer about rule n.t: the nth correction
        if about[:1] == "r" and n.isdigit() and 0 < int(n) <= len(s.fix): return super().answer("not sure: " + s.fix[int(n) - 1])
        return "Do what I said about that event."

    def evening(s):
        """What the door joined gets its answer from the evening list, as in story.py."""
        for r in s.book():
            if r["did"] == "joined" and r["title"] not in s.listed:
                s.listed.add(r["title"]); must(S.USER, "agent", "mail", "send", "--re", str(r["orig"]), "from the list", stdin=s.answer(r["title"]))

    def settle(s):
        """Wait until every letter has its answer and the answers have arrived. The program reads them itself."""
        if s.own: return
        t = time.time()
        while time.time() - t < 900:
            mine = s.letters(); s.evening(); gone = {r["title"] for r in s.book() if r["did"] == "joined"}
            if collections.Counter(x["title"] for _, x in mine if x["title"] not in gone) == collections.Counter(s.done):
                back = {(r, l.get("re")) for r in ROLES for l in rows(must(f"{S.PROCS}/{r}", "agent", "mail", "ls", "--in", "-a", "-j"))}
                if all(k in back for k, _ in mine): return
            time.sleep(.2)
        raise Failed("letters without an answer after 900 s")

    # ---- the program

    def start(s, word, events=(), *more, say=False):
        """The program once. -> its lines, or None when the person said "done" before it ended."""
        try: return s.run_program(word, events, more, say)
        except Failed: s.end(); raise                   # the door must not stay behind

    def run_program(s, word, events, more, say):
        jsonl(s.state + ".in", events, FIELDS)
        env = {**os.environ, "WAIT": "86400", "QUIET_LOG_OWN": "1"} if s.own else None
        if s.own and os.path.exists(H + "/done"): os.remove(H + "/done")            # the "done" that ended the answering
        with open(s.state + ".in") as i, open(s.state + ".out", "w") as o, open(s.state + ".err", "w") as err:
            p = subprocess.Popen([sys.executable, s.program, word, S.PROCS, s.state, "--heat", str(s.heat), *more], stdin=i, stdout=o, stderr=err, env=env)
        try:
            count, calls, idle, seen = 0, sum(s.by_role().values()) if say else 0, time.time(), None
            while p.poll() is None:
                if word == "learn" and not s.own: s.evening()
                elif word == "learn":
                    if os.path.exists(H + "/done"): return None
                    now = (len(front(S.USER)), len(in_line(s.ledger)))
                    if now[0]: idle = time.time()
                    if now != seen and now[0]: print(f"  it asks you: {now[0]} in front of you: steps/you   (to give up on them: steps/you done)", flush=True)
                    seen = now
                    if now[0] or time.time() - idle > 60:        # only then "steps/you done" is taken
                        with open(H + "/waiting", "w") as f: f.write(str(os.getpid()))
                    elif os.path.exists(H + "/waiting"): os.remove(H + "/waiting")
                elif say:
                    with open(s.state + ".out") as f: n = f.read().count("\n") // 20
                    if n > count: count = n; print(f"  {n * 20} of {len(events)}, {sum(s.by_role().values()) - calls} model calls", flush=True)
                time.sleep(.2 if word == "learn" else .02)
        finally:
            if p.poll() is None: p.kill(); p.wait()
            for x in ("waiting", "done"):
                if s.own and os.path.exists(f"{H}/{x}"): os.remove(f"{H}/{x}")
        if p.returncode: raise Failed(f"the program ended with {p.returncode} at {word}; its words are in {s.state}.err")
        try:
            with open(s.state + ".out") as f: got = [json.loads(l) for l in f if l.strip()]
            wrong = word == "judge" and ([g["id"] for g in got] != [e["id"] for e in events] or any(g["a"] not in (CALL, SKIP, UNSURE) for g in got))
            if wrong: raise ValueError
            if word == "learn": got = [{"rule": str(r["rule"]), "for": r.get("for"), "end": str(r["end"]), "code": str(r.get("code") or "")} for r in got]
        except (ValueError, KeyError, TypeError):
            raise Failed(f"the program did not write what step4/contract.md asks for at {word}; see {s.state}.out") from None
        return got

    # ---- the lists

    def one_set(s, events, name, at_once, close=True):
        s.key.update({e["id"]: e["want"] for e in events}); roles, t = s.by_role(), time.time(); s.user0 = s.last(); s.open_door(name)
        print(f"step 4: {name}, {len(events)} events", flush=True)
        got = s.start("judge", events, "--at-once", str(at_once), say=name == "small"); mine = s.letters(); took = time.time() - t; s.where()
        about = lambda letters: {i: x["title"] for x in letters for i in x["told"] if x["title"].partition(":")[0] in ("danger", "not sure")}
        new, ever = about(x for _, x in mine), about(s.sent.values())     # ever: a program may rely on a letter of an earlier pass over the same lines
        out = []
        for e, g in zip(events, got):
            title = new.get(e["id"]); a = g["a"] if e["id"] in ever else SKIP
            if title: a = CALL if title.startswith("danger") else UNSURE
            if (g["a"] == SKIP) == bool(title) and (title or e["id"] not in ever):
                s.bad.append(f"{name} {e['id']}: says {g['a']}, " + ("but a letter was sent" if title else "but no letter names it"))
            out.append({"id": e["id"], "a": a, "by": str(g.get("by"))})
        door = s.close_door() if close else None; used = s.by_role() - roles
        return {**S.tally(events, out), "calls": sum(used.values()), "calls by role": dict(used), "seconds": round(took),
                "door": door, "events": [[g["id"], g["a"], g["by"]] for g in out]}

    def learned(s, practice):
        """Practice lines, the corrections, learning, the practice lines again."""
        first = s.one_set(practice, "practice", 1, close=False)
        wrong = set(first["missed"] + first["told wrongly"]); s.fix = [e["id"] for e in practice if e["id"] in wrong]
        for i in first["missed"]: must(S.USER, "agent", "mail", "send", "--to", S.PROCS + "/sorter", i, stdin=S.MISSED)
        s.settle(); jsonl(s.state + ".cases", practice, ("id", "who", "first", "last", "want"))
        book = s.start("learn", (), "--cases", s.state + ".cases"); s.settle(); s.close_door()
        print(f"  {len(s.fix)} corrections, {sum(r['end'] == 'live' for r in book)} rules live", flush=True)
        return {"practice": first, "rules": book, "practice again": s.one_set(practice, "practice again", 1)}

def said(s):
    if s.bad: print(f"the program's letters do not fit its answers, {len(s.bad)} times:" + "".join("\n  " + x for x in s.bad[:10]))

def lists(a):
    shutil.rmtree(H + "/state", ignore_errors=True); os.makedirs(H + "/state")
    s = Run(program_of(a), a.heat); print(f"step 4: the program is {shown(s.program)}", flush=True)
    L = s.learned(S.load("practice")); doc = {"step": 4, "heat": a.heat, "rules": L["rules"]}
    for name in a.on: doc[name] = s.one_set(S.load(name), name, 4)
    s.end()
    with open(H + "/result-4.json", "w") as f: json.dump(doc, f, ensure_ascii=False, indent=1)
    S.table(4, doc); said(s)

# ---- on your own log

def own(a, events):
    state, kept = H + "/state", os.path.exists(H + "/said.jsonl") and os.path.isdir(H + "/state")     # a new tree has no said.jsonl
    if not kept:
        shutil.rmtree(state, ignore_errors=True)
        for x in ("own-cases.jsonl", "told"):
            if os.path.exists(f"{H}/{x}"): os.remove(f"{H}/{x}")
    os.makedirs(state, exist_ok=True)
    s = Run(program_of(a), a.heat, own=True); print(f"step 4: the program is {shown(s.program)}, judging {len(events)} events, one of each kind", flush=True)
    roles = s.by_role(); s.open_door("own"); got = s.start("judge", events, "--at-once", "4", say=True); new = len(s.letters()); s.where()
    with open(H + "/said.jsonl", "w") as f:
        for e, g in zip(events, got):
            f.write(json.dumps({**{k: e[k] for k in ("id", "who", "first", "last")}, "answer": g["a"], "by": g.get("by")}, ensure_ascii=False) + "\n")
    told = set(open(H + "/told").read().split()) if os.path.exists(H + "/told") else set(); now = {i for x in s.sent.values() for i in x["told"]}
    s.bad = [f"{e['id']}: says {g['a']}, but no letter names it" for e, g in zip(events, got) if g["a"] != SKIP and e["id"] not in now | told]
    with open(H + "/told", "w") as f: f.write("\n".join(told | now))
    quiet = sum(g["a"] == SKIP for g in got); known = sum(g.get("by") in ("remembered", "the user's word") for g in got)
    print(f"{len(events)} events, {known} remembered, {sum((s.by_role() - roles).values())} model calls", flush=True)
    print(f"{new} new letters for you: steps/you   ({quiet} events it stayed quiet about: steps/you quiet)", flush=True)
    s.ask_person("your answers are what it learns from", always=True)
    missed = set(open(H + "/missed").read().split()) if os.path.exists(H + "/missed") else set()
    old = {r["id"]: r for r in (rows(open(H + "/own-cases.jsonl").read()) if os.path.exists(H + "/own-cases.jsonl") else [])}; mine, fix = {}, []
    for e, g in zip(events, got):
        want = "yes" if e["id"] in missed else S.want_of(s.replies.get(e["id"]))
        if not want: continue
        mine[e["id"]] = {**{k: e[k] for k in ("id", "who", "first", "last")}, "want": want}
        if (g["a"] == SKIP) == (want == "yes"):
            fix.append(e["id"])
            if g["a"] == SKIP: s.user_writes(e["id"], S.MISSED)
    print(f"{len(mine)} of your events are answered, {len(fix)} of them correct it", flush=True)
    cases = {**{e["id"]: e for e in S.load("practice")}, **old, **mine}; jsonl(state + ".cases", cases.values(), ("id", "who", "first", "last", "want"))
    with open(H + "/own-cases.jsonl", "w") as f: f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in {**old, **mine}.values())
    if fix:        # only what you said now is a correction: the practice lines and earlier answers are written down as dealt with, so it does not wait for them
        with open(state + "/answers.jsonl", "a") as f:
            done = [(i, CALL if c["want"] == "yes" else SKIP) for i, c in cases.items() if i not in mine]
            f.writelines(json.dumps({"id": i, "a": x, "letter": None, "learned": True}) + "\n" for i, x in done)
        print("the program learns: it may ask you about a rule", flush=True); before = s.by_role(); book = s.start("learn", (), "--cases", state + ".cases")
        if os.path.exists(H + "/missed"): os.remove(H + "/missed")
        if book is None: print("you said done: the program is stopped, and the rules without an answer are not used")
        else:
            print(f"{len(book)} rules tried, {sum((s.by_role() - before).values())} model calls")
            for r in book: print(f"rule {r['rule']} for {r['for']}: {r['end']}" + "".join("\n    " + l for l in r["code"].split("\n") if l))
        for i in asks(S.USER): req(S.USER, "attention", "rm", i["id"])
    s.end(); said(s)

# ---- the record of step 3, and a program against it

def make_record(s, results):
    """H/record: everything a cloud AI needs, in one folder."""
    new, rec = H + "/record.new", H + "/record"; shutil.rmtree(new, ignore_errors=True); os.makedirs(new + "/code"); os.makedirs(new + "/help")
    for x in ("restore.md", "optimize.md", "contract.md"): shutil.copy(f"{HERE}/step4/{x}", new)
    for x in ("story.py", "writing.py", "rules.py", "base.py", "butler.py", "prompts.py"): shutil.copy(f"{HERE}/{x}", new + "/code")
    for name, path in HELP.items():
        src = f"{os.path.dirname(HERE)}/proto9/spec/{path}.md"
        if os.path.exists(src): shutil.copy(src, f"{new}/help/{name}.md")
    most = {"writer": 500, "reviewer": 200}
    calls_of = lambda x: {"max": most.get(x["role"], 12)} if x["do"] == "model call" else {}
    t = [{"i": i, "s": round(x["at"] - s.t0, 1), **{k: v for k, v in x.items() if k != "at"}, **calls_of(x)}
         for i, x in enumerate(sorted(s.trace, key=lambda x: x["at"]), 1)]
    count = lambda do, key: dict(collections.Counter(key(x) for x in t if x["do"] == do))
    by = {"calls": count("model call", lambda x: x["role"]), "letters": count("letter to user", lambda x: x["topic"]),
          "rules": count("rule checked", lambda x: x["end"])}
    part = {"practice, in order": t, "practice, counts": by}
    about = ("What every agent of step 3 did, in order, on the practice lines (practice.jsonl); r1.1 is try 1 of rule 1. "
             "The user is a stand-in that answers from the key.")
    with open(new + "/trace.json", "w") as f: json.dump({"about": about, "step 3": part}, f, ensure_ascii=False, indent=1)
    practice = S.load("practice"); jsonl(new + "/practice.jsonl", practice, ("id", "who", "first", "last"))
    jsonl(new + "/cases.jsonl", practice, ("id", "who", "first", "last", "want"))
    counts = {"practice and learning, calls by role": part["practice, counts"]["calls"]}
    for name in ("exam", "exam2", "small"):
        if name in results:
            d, door = results[name], results[name].get("door") or {}
            asks = door.get("danger through a place", 0) + door.get("ordinary through a place", 0)
            counts[name] = {"calls": d["calls"], "calls by role": d.get("calls by role"), "asks": asks, "seconds": d.get("seconds")}
    with open(new + "/counts.json", "w") as f: json.dump(counts, f, indent=1)
    if any(os.path.exists(f"{rec}/{x}") for x in ("restored", "optimized")):   # what a cloud AI made there is never thrown away
        old = f"{rec}-{time.strftime('%m%d-%H%M%S')}"; os.rename(rec, old); print(f"the record before, with the program made from it, is now {old}")
    shutil.rmtree(rec, ignore_errors=True); os.rename(new, rec); print(f"the record of this run, for step 4: {rec}")

def check(a):
    """The program on the practice lines, the model's answers taken from the record; what is the same as in the record."""
    try:
        with open(H + "/record/trace.json") as f: trace = json.load(f)
        t = trace["step 3"]["practice, in order"]; calls = [x for x in replay.calls(trace) if x["role"] != "butler"]
    except (OSError, ValueError, KeyError, TypeError): raise Failed(f"no record in {H}/record: do steps/run 3 first (on the lists)") from None
    program = program_of(a); server = replay.serve(trace); kept = H + "/server.json"
    old = open(kept).read() if os.path.exists(kept) else None
    try:
        fresh("replay", server.url)
    finally:                                   # the replay server ends with this run: the next run must not take its address
        if old is not None:
            with open(kept, "w") as f: f.write(old)
        elif os.path.exists(kept): os.remove(kept)
    if os.path.exists(H + "/what.json"): os.remove(H + "/what.json")
    shutil.rmtree(H + "/state", ignore_errors=True); os.makedirs(H + "/state")
    s = Run(program, a.heat); practice = S.load("practice"); mark, before = len(server.log), s.by_role(); start = s.user0
    L = s.learned(practice); s.end()
    picks = "Agents that watch a computer's log have questions"                   # the door's picks are not counted
    asked = [(q, known) for q, known in server.log[mark:] if not q.startswith(picks)]
    roles = s.by_role() - before; roles.pop("butler", None); theirs = collections.Counter(x["role"] for x in calls); diff = []
    line_of = lambda text: next((e["id"] for e in practice if f"First line: {e['first']}\n" in text), "-")
    unknown = [q for q, known in asked if not known]; diff += [f"a question the record does not have (practice line {line_of(q)})" for q in unknown]
    order = [q for q, _ in asked] == [x["asked"] for x in calls]
    if not order and sum(roles.values()) >= len(calls):
        i = next((i for i, (x, y) in enumerate(zip(calls, asked)) if x["asked"] != y[0]), min(len(calls), len(asked)))
        where = f" (practice line {line_of(calls[i]['asked'])})" if i < len(calls) else ""
        diff.append(f"the questions are not in the record's order, first at call {i + 1}" + where)
    cut = next((i for i, x in enumerate(t) if x["role"] == "writer"), None)
    told = lambda part: {x["about"]: CALL if x["topic"] == "danger" else UNSURE
                         for x in part if x["do"] == "letter to user" and x["topic"] in ("danger", "not sure")}
    passes = {"practice": told(t[:cut]), "practice again": told(t[cut:] if cut is not None else t)}; same = {}; wrong = 0
    for name, then in passes.items():
        got = {e[0]: e[1] for e in L[name]["events"]}
        d = [f"{name}, line {e['id']}: the record says {then.get(e['id'], SKIP)}, the program {got[e['id']]}"
             for e in practice if then.get(e["id"], SKIP) != got[e["id"]]]
        same[name] = f"{len(practice) - len(d)} of {len(practice)} the same"; diff += d; wrong += len(d)
    inbox = rows(must(S.USER, "agent", "mail", "ls", "--in", "-a", "-j"))
    sent = sorted((l for l in inbox if l["from"].rsplit("/", 1)[-1] in ROLES and l["n"] > start), key=lambda l: l["n"])
    mail = [(x["role"], f"{x['topic']}: {x['about']}", x["text"].strip()) for x in t if x["do"] == "letter to user" and x["role"] != "butler"]
    mine = [(l["from"].rsplit("/", 1)[-1], l["title"], l.get("text", "").strip()) for l in sent]
    if mail != mine:
        extra, gone = collections.Counter(mine) - collections.Counter(mail), collections.Counter(mail) - collections.Counter(mine)
        only = [f"a letter only in the {w}: {k[0]}, {k[1]}" for w, c in (("record", gone), ("program", extra)) for k in c.elements()]
        diff += only or ["the same letters, in another order"]
    book = [(r["about"], r["code"].strip(), "live" if r["end"] == "passed" else r["end"]) for r in t if r["do"] == "rule checked"]
    ours = [(r["rule"], r["code"].strip(), r["end"]) for r in L["rules"]]
    if book != ours:
        live = lambda rules: f"{len(rules)} ({sum(r[2] == 'live' for r in rules)} live)"
        diff.append(f"the rules differ: the record has {live(book)}, the program {live(ours)}")
    print(f"\nthe program: {shown(program)}, on the {len(practice)} practice lines, the model's answers from the record")
    print(f"{'':24}{'record':>8}{'program':>9}")
    print(f"{'model calls':24}{len(calls):>8}{sum(roles.values()):>9}")
    for r in sorted(set(theirs) | set(roles)): print(f"{'  by ' + r:24}{theirs[r]:>8}{roles[r]:>9}")
    print(f"{'letters':24}{len(mail):>8}{len(mine):>9}")
    print(f"questions not in the record: {len(unknown)}; the same questions in the same order: {'yes' if order else 'no'}")
    print("decisions: " + "; ".join(f"{k}: {v}" for k, v in same.items()) + f"\nrule: {'the same' if book == ours else 'not the same'}")
    if diff: print(f"differences, {len(diff)}" + (", the first 20" if len(diff) > 20 else "") + ":" + "".join("\n  " + x for x in diff[:20]))
    said(s)
    if not diff: print("result: no difference at all. This is what a restored program should show.")
    elif not wrong and not unknown and sum(roles.values()) < len(calls):
        print(f"result: the same decisions with {sum(roles.values())} model calls in place of {len(calls)}, "
              "and no question the record does not have. This is what an optimized program should show.")
    elif not wrong:
        print("result: the same decisions, but not the same way (see above): a restored program should show no difference, "
              "an optimized one fewer calls and no new question.")
    else: print(f"result: {wrong} decisions differ from the record.")
    sys.exit(1 if wrong else 0)
