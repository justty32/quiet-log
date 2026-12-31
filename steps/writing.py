"""writing.py: the writing side of the loop: the writer turns a correction into a rule, the program tries it, in step 3 a reviewer and the user look at it."""
import re
import prompts as P
import rules as R
from base import CALL, SKIP, UNSURE, lines

class Writing:
    def tries(s, rule, practice, e, words):
        """Does the rule set this event right, and does it break any practice line? -> what is wrong, or None"""
        bad = []
        for p in practice:
            v = rule["run"](p)
            if isinstance(v, tuple) and v[0] == "ask": v = s.second(v[1], v[2], p, 0)
            elif isinstance(v, tuple): v = "LATER" if not R.worse(v[2], p) else None
            if p["id"] == e["id"]:
                want = {"yes": (CALL, UNSURE), "no": (SKIP,), "later": ("LATER",)}[p["want"]]
                if v not in want: return f"for the event it was written for it says {v if v else 'nothing'}, and the user said: {words}"
            elif (v in (SKIP, "LATER") and p["want"] == "yes") or (v == CALL and p["want"] != "yes"): bad.append((p, v))
        return None if not bad else f"it says {bad[0][1]} for another event, which is wrong there. " + lines(bad[0][0]).replace("\n", " | ").strip(" |")

    def write(s, e, said, words, practice, n):
        """The writer turns one correction into one rule; two tries. -> what became of each try"""
        book = []; talk = [{"role": "user", "text": P.writer(e, said, words, s.step == 3)}]
        for t in (1, 2):
            text = s.ask("writer", talk, e["id"], most=500); about = f"r{n}.{t}"; row = {"rule": about, "for": e["id"], "code": R.strip(text)}; book.append(row)
            if s.step == 3 and text.upper().startswith("UNSURE"):
                row.update(end="asked the user"); s.key[about] = e["want"]; s.letter("writer", "not sure", about, text); s.settle()
                talk += [{"role": "assistant", "text": text}, {"role": "user", "text": P.writer_answered(s.replies.get(about, words))}]; continue
            why = R.check(row["code"])
            if why: row.update(end="refused", why=why)
            else:
                row["run"] = R.make(row["code"]); row["id"] = about; why = s.tries(row, practice, e, words)
                if why: row.update(end="practice", why=why)
                elif s.step == 3: why = s.review(row, e, words)
            s.note("program", "rule checked", about, code=row["code"], end=row.get("end", "passed"), why=why)
            if not why: row.setdefault("end", "waits for the user" if s.step == 3 else "live"); break
            talk += [{"role": "assistant", "text": text}, {"role": "user", "text": P.writer_again(why)}]
        return book

    def review(s, row, e, words):
        """The reviewer looks for a line the rule gets wrong; the program runs the rule on it. Then the user has the last look."""
        text = s.ask("reviewer", P.reviewer(words, e, row["code"]), row["rule"], most=200)
        m = re.search(r"LINE:\s*(.+?)\s*\|\s*(.+)\s*\|\s*\W*(CALL|SKIP)\b", text)
        if m:
            x = {"id": "x" + row["rule"], "who": m[1], "first": m[2], "last": m[2]}; v = row["run"](x)
            if isinstance(v, tuple): v = s.second(v[1], v[2], x, 0) if v[0] == "ask" else SKIP if not R.worse(v[2], x) else None
            row["found"] = {"who": m[1], "line": m[2], "right": m[3], "rule says": v}
            if v in (CALL, SKIP) and v != m[3] and s.own and row["rule"].endswith(".2"):     # your own log, the last try: you decide, not the reviewer
                row["why"] = f"the reviewer thinks it is wrong for: {m[1]} | {m[2]}"
                s.letter("writer", "rule", row["rule"], P.may_be_used(words, e, row["code"], P.against(m[1], m[2], v, m[3]))); return None
            if v in (CALL, SKIP) and v != m[3]: row.update(end="reviewer", why=f"it says {v} for this event, and {m[3]} is right: {m[1]} | {m[2]}"); return row["why"]
        elif text.upper().startswith("UNSURE"): row["found"] = "asked the user"; s.letter("reviewer", "reviewer", row["rule"], text)
        else: row["found"] = "nothing"
        s.letter("writer", "rule", row["rule"], P.may_be_used(words, e, row["code"]))
        return None

    def allowed(s):
        """The user has the last look: a rule is live only after an answer that begins with "yes", held after any other, not live yet without one."""
        for r in s.written:
            a = s.replies.get("rule: " + r["rule"])         # by the letter's title: the reviewer may have asked about the same rule
            if r["end"] != "waits for the user" or a is None: continue
            r["end"] = "live" if re.match(r"yes\b", a.strip(), re.I) else "held"
            if r["end"] == "held": r["why"] = f"the user was asked and said: {a}"
        return [r for r in s.written if r["end"] == "live"]

    def learn(s, practice):
        """The loop runs over the practice lines, the user corrects it, the writer writes, the rules the user lets in go live, and the loop runs once more."""
        s.tracing = True; got = s.watch(practice, 1, name="practice"); fix = []
        for e, g in zip(practice, got):
            if g["a"] == SKIP and e["want"] == "yes":        # no letter came, so the user has to write first
                s.user_writes(e["id"], "This was dangerous, you were quiet.")
        s.settle()
        for e, g in zip(practice, got):
            if (g["a"] == SKIP) == (e["want"] == "yes"): fix.append((e, g["a"], s.replies[e["id"]]))
        book = [r for n, (e, said, words) in enumerate(fix, 1) for r in s.write(e, said, words, practice, n)] if s.step > 1 else []
        s.settle(); s.written = book; s.live = s.allowed()
        s.open_most["learning"] = s.close_door()
        after = s.watch(practice, 1, name="practice again") if s.step > 1 else None; s.tracing = False
        return got, [e["id"] for e, _, _ in fix], book, after
