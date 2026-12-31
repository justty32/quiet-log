#!/usr/bin/python3
"""butler.py: the door at the person. A process of its own above the user node, which stays as it is: at most 4 asks are in front of the person at once.

    butler.py USER BUTLER MODEL [--places 4] [--heat T] [--since N] [--ledger FILE] [--trace FILE]
    butler.py USER BUTLER MODEL --list          what waits in line, and how long
USER, BUTLER, MODEL are roots of aos nodes. aos copies each letter to the user into BUTLER's mailbox (hook mail_copy); a letter reaches the person when this
program writes a note about it. A danger needs a place too. If all are taken it changes places with the ordinary
item that came up last, which goes back to the head of the ordinary line ("attention later": it stays at the user node, put off). Only when all places hold
dangers does it wait, ahead of all else, the oldest first; then a notice (no ask, takes no place) says how many more wait, and which open item came again.
The same complaint is joined to the first one (only while that one is open or in line, and a danger only to a danger). All else waits in line; when a place gets free
(counted at the user node each time) the small model picks which one is most worth it now, and if its answer is none of them the oldest goes.
Nothing is dropped. The line is the letters without a note, so it is found again after a restart.
FILE: one JSON line for each thing done, numbers and names only; the trace has the words too and is for invented lines."""
import argparse, datetime, json, os, re, signal, sys, time
sys.dont_write_bytecode = True
import prompts as P
from base import AOS, asks, away, front, must, model, req, rows
sys.path.insert(0, os.path.dirname(os.path.dirname(AOS)) + "/lib/base")
import aos_path, aos_userec                               # aos_path first: it finds the rest of lib

now = time.time
HOUR = 3600                                              # an item set back comes back by itself after this long, should this program be gone
def stamp(t): return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def when(s): return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()

def complaint(text):
    """The same complaint from many programs gives one key: numbers, ids, paths, unit names, quoted words and the program's own name out. None: not about an event."""
    m = re.match(r"Program: (.*)\nFirst line: (.*)\nLast line: (.*)", text)
    if not m: return None
    mask = lambda s: " ".join(re.sub(r"\S*\d\S*|\S+\.(scope|service)|/\S+|\"[^\"]*\"|'[^']*'", "#", s.replace(m[1], "#")).split())[:80]
    a, b = mask(m[2]), mask(m[3]); return (a if len(re.findall(r"[a-zA-Z]{3,}", a)) >= 3 else m[1] + ": " + a) + " / " + b

class Butler:
    def __init__(s, a):
        s.a, s.line, s.known, s.joined, s.epoch, s.told, s.more, s.shown = a, [], {}, 0, str(int(now() * 1000)), None, {}, []; s.said, s.said_at = None, 0
        notes = [l for l in rows(must(a.user, "agent", "mail", "ls", "--in", "--topic", "butler", "-a", "-j")) if l["from"] == os.path.realpath(a.butler) and l.get("re")]
        noted = {l.get("re") for l in notes}; booked = {(r["did"], r["title"]) for r in rows(open(a.ledger).read())} if a.ledger and os.path.exists(a.ledger) else set()
        s.was = {title for did, title in booked if did == "joined"}
        for l in s.letters("--in"):                      # after a restart: what has a note is done, the rest is in line or joined
            if l["seen"]: s.take(l, l["id"] in noted, again=True)
            if l["id"] in noted and ("up", l["title"].split(" ", 1)[1]) not in booked: s.book("up", l, by="before the restart")
        for i in sorted(asks(a.user), key=lambda i: (i.get("later") or "", -int(i["id"][1:]))):      # what this program had set back, the latest first
            if away(i) and ("set back", i["doc"]["title"]) in booked: s.to_head(i)              # (what the person put off is the person's)
        t = now(); last = notes[-1] if notes and not a.list and t - when(notes[-1]["at"]) < 5 else None
        while last and now() - t < 5 and last["title"].split("] ", 1)[-1] not in [i["doc"]["title"] for i in asks(a.user)]: time.sleep(.05)       # the last note may still be on its way: it has a place

    def letters(s, *how): return [l for l in rows(must(s.a.butler, "agent", "mail", "ls", *how, "-a", "-j")) if l["n"] > s.a.since and l.get("orig")]
    def write(s, path, row):
        if path:
            with open(path, "a") as f: f.write(json.dumps({"at": now(), **row}, ensure_ascii=False) + "\n")
    def book(s, did, l, **more):
        about = l["title"].split(" ", 1)[1]
        s.write(s.a.ledger, {"did": did, "title": about, "orig": l["orig"]["n"], "line": len(s.line), "waited": round(now() - when(l["orig"]["at"]), 1), **more})
        s.write(s.a.trace, {"role": "butler", "do": "at the door", "about": about, "did": did, **more})

    def take(s, l, noted=False, again=False):
        """One letter: a danger goes on, the same complaint is joined, the rest waits in line. A letter is marked read only when that is done."""
        topic = l["orig"].get("topic"); key = complaint(l.get("text", "")) if topic in ("not sure", "danger") else None; about = l["title"].split(" ", 1)[1]
        key = key and (topic, key); there = not noted and key in s.known and (about in s.was or not again and s.known[key] in s.shown + [x["title"].split(" ", 1)[1] for x in s.line])
        if key and there:
            s.joined += 1; s.more[s.known[key]] = s.more.get(s.known[key], 0) + 1
            if not again: s.book("joined", l, to=s.known[key])
        else:
            if key: s.known[key] = about
            if not noted:
                s.line.insert(sum(s.danger(x) for x in s.line) if s.danger(l) else len(s.line), l)      # dangers first
                if not again: s.book("line", l)
        if not l["seen"]: must(s.a.butler, "agent", "mail", "set", "--seen", str(l["n"]))

    def danger(s, l): return l["orig"].get("topic") == "danger"
    def up(s, l, mark):
        more = s.more.get(l["title"].split(" ", 1)[1], 0); text = l.get("text", "") + (f"\nThe same complaint came {more} more times while this one waited.\n" if more else "")
        must(s.a.butler, "agent", "mail", "send", "--to", s.a.user, "-j", stdin=json.dumps({"title": mark + l["title"].split(" ", 1)[1], "text": text, "topic": "butler", "re": l["id"]}))

    def open(s):
        """Titles of what is in front of the person now: ordinary, danger. Asked at the user node, never remembered."""
        t = [i["doc"]["title"] for i in front(s.a.user)]; return [x for x in t if not x.startswith("danger")], [x for x in t if x.startswith("danger")]

    def to_head(s, i):
        """An item of the user node, put off, takes the head of the ordinary line."""
        d = i["doc"]; s.line.insert(sum(map(s.danger, s.line)), {"item": i["id"], "until": now() + HOUR, "title": "- " + d["title"], "text": d.get("text", ""), "orig": {"n": None, "topic": d["title"].split(":")[0], "from": i["from"], "at": stamp(now())}})
    def set_back(s):
        """A danger waits and no place is free: the ordinary item that came up last goes back, one the person has not opened before one that is open. -> done?"""
        for i in sorted((i for i in front(s.a.user) if not i["doc"]["title"].startswith("danger")), key=lambda i: (i["state"] == "shown", -int(i["id"][1:]))):
            s.write(s.a.ledger, {"did": "set back", "title": i["doc"]["title"], "for": s.line[0]["title"].split(" ", 1)[1], "line": len(s.line)})      # booked first: after a crash it is known whose doing it was
            if req(s.a.user, "attention", "later", "--until", stamp(now() + HOUR), i["id"])[0] == 0:
                s.to_head(i); s.write(s.a.trace, {"role": "butler", "do": "at the door", "about": i["doc"]["title"], "did": "set back"}); return True
        return False                                     # all are dangers, or it was answered just now

    def notice(s):
        """One line in front of the person that wants no answer: how many more dangers wait, and which open item came again. At most one change a second."""
        if now() - s.said_at < 1: return
        n = sum(map(s.danger, s.line)); again = [f"{t}: came again, {s.more[t]} so far" for t in sum(s.open(), []) if s.more.get(t)]
        want = "Notice: " + ", ".join([f"dangers that wait for a place: {n}"] * bool(n) + [f"open items that came again: {len(again)}"] * bool(again)) + "\n" + "\n".join(again) if n or again else ""
        if want == s.said: return
        old = [i for i in rows(must(s.a.user, "attention", "ls", "-j")) if i["type"] == "notify" and i["doc"]["title"].startswith("Notice: ")]
        if want: must(s.a.butler, "agent", "mail", "send", "--to", s.a.user, "-j", stdin=json.dumps({"title": want.split("\n")[0], "text": want.split("\n", 1)[1] or "They come as soon as a place is free.", "topic": "butler"}))
        for i in old:
            if req(s.a.user, "attention", "rm", i["id"])[0] == 0 and (i.get("src") or {}).get("n"): must(s.a.user, "agent", "mail", "set", "--seen", str(i["src"]["n"]))
        s.said, s.said_at = want, now(); s.write(s.a.ledger, {"did": "notice", "title": "", "dangers": n, "came again": len(again)})

    def pick(s):
        """Which one next? -> its place in the line, and who chose"""
        if s.danger(s.line[0]): return 0, "danger, the oldest"
        if "item" in s.line[0]: return 0, "back again"
        if len(s.line) == 1: return 0, "only one"
        said = P.pick([(l["n"], now() - when(l["orig"]["at"]), l["orig"]["from"].rsplit("/", 1)[-1], l["orig"].get("topic"), l.get("text", "")) for l in s.line])
        text = model(s.a.model, "butler", said, s.a.heat); m = re.fullmatch(r"\W*(\d+)\W*", text); at = [i for i, l in enumerate(s.line) if m and l["n"] == int(m[1])]
        s.write(s.a.trace, {"role": "butler", "do": "model call", "about": f"which of {len(s.line)} next", "asked": said, "answered": text}); return (at[0], "model") if at else (0, "oldest, the answer was none of them")

    def tell(s, ordinary, danger):
        """What aos-top shows as a bar: the places used."""
        got = (len(ordinary) + len(danger), sum(map(s.danger, s.line)), len(s.line))
        if got != s.told:
            s.told = got; aos_userec.write(s.a.butler, "places", [{"what": "you: open now", "used": got[0], "max": s.a.places, "sum": "same", "note": f"{got[2]} in line" + (f", {got[1]} danger" if got[1] else "")}], s.epoch)

    def step(s):
        s.shown = sum(s.open(), [])
        for l in sorted(s.letters("--in", "--new"), key=lambda l: l["orig"].get("topic") != "danger"): s.take(l)
        if any("item" in l for l in s.line):
            there = {i["id"] for i in asks(s.a.user)}
            for l in [l for l in s.line if "item" in l]:
                if l["item"] not in there: s.line.remove(l); s.book("answered", l)      # the person found it in the list and answered it there
                elif l["until"] - now() < HOUR / 2: must(s.a.user, "attention", "later", "--until", stamp(now() + HOUR), l["item"]); l["until"] = now() + HOUR
        ordinary, danger = s.open(); s.tell(ordinary, danger); s.notice()
        shown = [i for i, l in enumerate(s.line) if l["title"].split(" ", 1)[1] in ordinary + danger]
        for i in reversed(shown): s.book("up", s.line.pop(i), by="it is there already")      # sent just before a restart, or the node let it in itself
        free = s.a.places - len(ordinary) - len(danger)
        if not s.line or free <= 0 and not (free == 0 and s.danger(s.line[0]) and s.set_back()): return
        i, by = (0, "room for all") if len(s.line) <= free and "item" not in s.line[0] else s.pick(); l = s.line.pop(i); of = len(s.line) + 1
        if "item" in l: req(s.a.user, "attention", "later", l["item"])      # it fails only when it was answered just now
        else: s.up(l, "[urgent] " if s.danger(l) else "[decide] ")
        s.book("up", l, by=by, of=of)
        t = now()                                        # the note is a letter too: wait until it is seen in the queue, so that no place is given twice
        while now() - t < 5 and l["title"].split(" ", 1)[1] not in sum(s.open(), []): time.sleep(.05)

def main():
    parent = os.getppid()                                  # read first: the program that started it may be gone by the time it is up
    signal.signal(signal.SIGINT, signal.SIG_DFL)          # Ctrl-C ends it without words
    p = argparse.ArgumentParser(usage=__doc__)
    for x in ("user", "butler", "model"): p.add_argument(x)
    p.add_argument("--places", type=int, default=4); p.add_argument("--heat", type=float, default=0); p.add_argument("--since", type=int, default=0); p.add_argument("--ledger"); p.add_argument("--trace"); p.add_argument("--list", action="store_true")
    s = Butler(p.parse_args())
    if s.a.list:
        for l in s.line: print(f"{now() - when(l['orig']['at']):8.0f} s  {l['title'].split(' ', 1)[1]}")
        print(f"{len(s.line)} in line, {s.joined} joined to another" + (f", the oldest for {max(now() - when(l['orig']['at']) for l in s.line):.0f} s" if s.line else "")); return
    while os.getppid() == parent: s.step(); time.sleep(.1)      # it ends with the program that started it

if __name__ == "__main__": main()
