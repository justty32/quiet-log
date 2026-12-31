"""ask: the logic of the tool `ask` (proto9/spec/agent/ask-tool.md): a thin tool before attention that keeps the user's answers in a book and never reuses an authorization.

One program, tool/base/ask/.exec, three ways: the tool (arguments JSON on stdin, the settings as argv), `setup X [settings]`
and `unset X`, and `seen X`, which its own new_mail hook runs. Everything about another node goes through `aos req`.
State: X/agent/ask/open.json (questions of X that may still be answered), written whole under X/agent/ask/lock.
The book: JSONL, only appended to, under <book>.lock."""
import contextlib
import hashlib
import json
import os
import re
import sys
import unicodedata

from aos_tool import toolio
from aos_tool.req import aos_cmd
from aos_tool.start import now_iso, req
from aos_tool.userask import TAKEN, user_node
from aos_tool.layer import platfile, platpath

HOOK = "ask_seen"
REPLACED = ("user_ask", "user_notify")      # setup takes these off: one way to the user
LONGEST, MARK_MAX, HINTS = 2000, 200, 5
MEMORY_KINDS = ("decide", "open")           # "do" and "review" ask for an act or a look, not a choice
MODES = ("setup", "unset", "seen")
USAGE = "usage: .exec setup|unset X, or as a tool: .exec [--book /abs/file] [--owner]"
# A net, not a proof. English: whole words (no ASCII letter or digit on either side, so git_push counts, and push between Chinese characters);
# Chinese: substrings.
AUTH_WORDS = re.compile(
    r"(?<![a-z0-9])(?:push(?:es|ed|ing)?|delet(?:e|es|ed|ing|ion|ions)|rm|send(?:s|ing)?|sent|deploy(?:s|ed|ing|ment|ments)?|"
    r"publish(?:es|ed|ing)?|pay(?:s|ing|ment|ments)?|paid|authori[sz](?:e|es|ed|ing|ation|ations)|permissions?|"
    r"forc(?:e|es|ed|ing)|reset(?:s|ting)?|overwrit(?:e|es|ing|ten)|overwrote|remov(?:e|es|ed|ing|al|als)|"
    r"eras(?:e|es|ed|ing|ure)|wip(?:e|es|ed|ing)|drop(?:s|ped|ping)?|upload(?:s|ed|ing)?|releas(?:e|es|ed|ing)|"
    r"buy(?:s|ing)?|bought|purchas(?:e|es|ed|ing))(?![a-z0-9])"
    "|(?<![類类])推(?![薦荐測测論论估])"       # the character for push, but not inside the words for recommend, guess, infer, estimate, by analogy
    "|刪|删|寄|送出|發佈|發布|发布|部署|付款|授權|授权|權限|权限|移除|清空|清掉|覆蓋|覆盖|上傳|上传|公開|公开|買|买|發出|发出")


def usage(why):
    print("ask: error: %s\n%s" % (why, USAGE), flush=True)
    sys.exit(2)


def refuse(why):
    print("ask: %s" % why, flush=True)
    sys.exit(1)


def settings(words):
    """-> {"book": path or None, "owner": bool}; usage() when the words are wrong."""
    out, rest = {"book": None, "owner": False}, list(words)
    while rest:
        w = rest.pop(0)
        if w == "--owner":
            out["owner"] = True
        elif w == "--book" and rest and platpath.is_abs(rest[0]):
            out["book"] = os.path.normpath(rest.pop(0))
        else:
            usage("bad setting %s (--book takes an absolute file)" % w)
    return out


def squeeze(s):
    return " ".join(str(s).split())


def strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, (list, dict)):
        for x in v.values() if isinstance(v, dict) else v:
            yield from strings(x)


def auth_words(v):
    """Does any string in v hold a word of AUTH_WORDS."""
    return any(AUTH_WORDS.search(unicodedata.normalize("NFKC", s).casefold()) for s in strings(v))


def options_of(item):
    opts = item.get("options")
    return [{"key": str(o.get("key", "")), "text": str(o.get("text", "")), "then": str(o.get("then", ""))}
            for o in (opts if isinstance(opts, list) else []) if isinstance(o, dict)]


def key_of(topic, kind, item):
    what = [topic, kind, squeeze(item.get("title", "")).casefold(), squeeze(item.get("text") or ""),
            sorted([o["key"], squeeze(o["text"]), squeeze(o["then"])] for o in options_of(item))]
    return hashlib.sha256(json.dumps(what, ensure_ascii=False).encode("utf-8", "replace")).hexdigest()


# ---- the book

@contextlib.contextmanager
def locked(path):
    with platfile.lock(path):
        yield


def read_lines(path):
    """The lines of the book that can be read; a broken one is skipped (and stays in the file)."""
    out = []
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return out
    for line in raw.split(b"\n"):
        try:
            o = json.loads(line)
            if type(o["n"]) is int and ("rm" in o or all(isinstance(o[k], str) for k in
                                                         ("key", "topic", "title", "answer", "who"))):
                out.append(o)
        except (ValueError, KeyError, TypeError):
            pass
    return out


def live(lines):
    """-> {key: line}: per key the last line counts; when that one is removed the key has no answer (an older
    line, which it corrected, does not come back)."""
    last, gone = {}, set()
    for o in lines:
        if "rm" in o:
            gone.add(o["rm"])
        else:
            last[o["key"]] = o
    return {k: o for k, o in last.items() if o["n"] not in gone}


def book_read(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with locked(path + ".lock"):
        return read_lines(path)


def book_add(path, make):
    """Append the line make(lines) gives (a dict without n), numbered under the lock; None appends nothing."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with locked(path + ".lock"):
        lines = read_lines(path)
        new = make(lines)
        if new is None:
            return None
        n = max((o["n"] for o in lines), default=0) + 1
        data = (json.dumps(dict({"n": n}, **new), ensure_ascii=False) + "\n").encode("utf-8", "replace")
        with platfile.open_plain(path, "a", follow=True, private=True) as f:
            with contextlib.suppress(OSError):      # a shared book of another owner: its mode is theirs
                platfile.make_private(f)
            size = os.fstat(f.fileno()).st_size
            if size:
                f.seek(size - 1)
                if f.read(1) != b"\n":
                    data = b"\n" + data             # after a half-written line
            f.write(data)
        return n


# ---- X's open questions

def state_dir(x):
    d = os.path.join(x, "agent", "ask")
    os.makedirs(d, exist_ok=True)
    return d


@contextlib.contextmanager
def open_of(x):
    """X/agent/ask/open.json under the lock: yields {"<user node> <item id>": entry} and writes it back (temp + rename)."""
    d = state_dir(x)
    path = os.path.join(d, "open.json")
    with locked(os.path.join(d, "lock")):
        try:
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
        except FileNotFoundError:
            entries = {}
        except (OSError, ValueError) as e:
            refuse("cannot read %s (%s); look at it, or move it away" % (path, e))
        yield entries
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=1)
        platfile.replace(path + ".tmp", path)


def who_answers(u, me):
    """-> ("user" or "other: W", "") or (None, why): the user node cannot be asked."""
    rc, out = req(u, "attention", "status", "--from", me)
    if rc:
        return None, out
    for line in out.splitlines():
        if line.startswith(("answered by ", "answered by:")):
            return "other: " + line[len("answered by"):].strip(": "), ""
    return "user", ""


def answers(u, me, mine):
    """mine = {id: entry} of one user node -> {id: (state, text, time)}; state answered, waiting or gone. An id left
    out could not be told now. Called with no lock held."""
    rc, out = req(u, "attention", "ls", "--from", me, "--state", "all", "-j")
    got = {}
    if rc == 0:
        items, unread = {}, False
        for line in out.splitlines():
            try:
                o = json.loads(line)
                items[o["id"]] = o
            except (ValueError, KeyError, TypeError):
                unread = True
        for iid, e in mine.items():
            it = items.get(iid)
            if it is None and unread:
                continue                            # it may be the line that cannot be read
            state = it.get("state") if it else None
            if it is None or (it.get("doc") or {}).get("title") != e["title"] \
                    or state in ("dropped", "expired", "withdrawn", "replaced"):
                got[iid] = ("gone", "", "")
            elif state == "answered" and isinstance((it.get("answer") or {}).get("text"), str):
                got[iid] = ("answered", it["answer"]["text"], it["answer"].get("at") or now_iso())
            else:
                got[iid] = ("waiting", "", "")      # queued, shown, proxied: the user may still answer
    elif rc == 2:                                   # a door takes no ls, only listen
        for iid in mine:
            rc, out = req(u, "attention", "listen", "-t", "0.01", iid)
            if rc == 0:
                got[iid] = ("answered", out, "")
            elif rc == 1 and (out.startswith(("dropped", "expired", "withdrawn", "replaced")) or "no item" in out):
                got[iid] = ("gone", "", "")
    return got


def remember(e, iid, who, text, at):
    """One new answer of item iid into its book."""
    def make(lines):
        earlier = [o["n"] for o in lines if o.get("item") == iid and o.get("key") == e["key"] and o.get("from") == e["from"]]
        if len(text) > LONGEST:                     # not remembered, and what it corrects must not stay
            return {"rm": earlier[-1], "at": now_iso()} if earlier else None
        return {"at": at or now_iso(), "key": e["key"], "topic": e["topic"], "kind": e["kind"],
                "auth": e["auth"] or auth_words(text), "title": e["title"], "options": e["options"], "answer": text,
                "who": who, "item": iid, "from": e["from"], "cwd": e["cwd"], "mark": e["mark"],
                "fixes": earlier[-1] if earlier else None}
    book_add(e["book"], make)


def collect(x):
    """Look at every question of X that may have a new answer; record it, forget the ones that are over."""
    with open_of(x) as entries:
        todo = {k: dict(v) for k, v in entries.items()}
    for u in sorted({e["u"] for e in todo.values()}):
        mine = {k.rsplit(" ", 1)[1]: e for k, e in todo.items() if e["u"] == u}
        me = next(iter(mine.values()))["from"]
        got = answers(u, me, mine)
        who = None
        if any(s == "answered" for s, _, _ in got.values()):
            who, why = who_answers(u, me)
            if who is None:
                print("ask: %s does not say who answers (%s); tried again later" % (u, why), file=sys.stderr)
        with open_of(x) as entries:
            for iid, (state, text, at) in got.items():
                k = "%s %s" % (u, iid)
                e = entries.get(k)
                if e is None or e["key"] != mine[iid]["key"]:
                    continue
                if state == "gone":
                    del entries[k]
                    continue
                done = e.get("done")
                if state != "answered" or who is None or (done and (done[1] == text or (at and at < done[0]))):
                    continue
                try:
                    remember(e, iid, who, text, at)
                except OSError as err:
                    print("ask: cannot write %s (%s); tried again later" % (e["book"], err), file=sys.stderr)
                    continue
                e["done"] = [at, text]


# ---- setup and unset

def need(x, *words):
    rc, out = req(x, *words)
    if rc:
        refuse("`aos req %s %s` failed (exit %d): %s" % (x, " ".join(words), rc, out))
    return out


def our_tool(x, here):
    """-> (True: the tool "ask" on X is this one, False: another, None: none; the words it was added with)."""
    rc, out = req(x, "agent", "tools", "get", "ask")
    if rc:
        return None, []
    with open(os.path.join(here, "tooldef.json"), encoding="utf-8") as f:
        mine = json.load(f)
    try:
        got = json.loads(out)
        return got.get("inputSchema") == mine["inputSchema"], got.get("argv", [])
    except (ValueError, AttributeError):
        return False, []


def hooks(x):
    return [line.split("\t") for line in need(x, "agent", "hook", "new_mail", "ls").splitlines()]


def setup(here, x, words):
    settings(words)
    exe = os.path.join(here, ".exec")
    mine, argv = our_tool(x, here)
    if mine is False:
        refuse("%s has another tool named ask (or ask of an older install); `aos req %s agent tools rm ask` first" % (x, x))
    if not mine or argv != words:
        req(x, "agent", "tools", "rm", "ask")
        need(x, "agent", "tools", "add", "--", exe, *words)
    for name in REPLACED:
        if req(x, "agent", "tools", "get", name)[0] == 0:
            need(x, "agent", "tools", "rm", name)
            print("taken off: the tool %s (ask takes its place)" % name)
    want = "%s seen %s" % (exe, x)
    have = [r[2] for r in hooks(x) if len(r) > 2 and r[0] == HOOK]
    if have != [want]:
        if have:
            need(x, "agent", "hook", "new_mail", "rm", HOOK)
        need(x, "agent", "hook", "new_mail", "add", "--name", HOOK, "--", exe, "seen", x)
    print("ask is set up on %s" % x)


def unset(here, x):
    if our_tool(x, here)[0]:
        need(x, "agent", "tools", "rm", "ask")
    if any(r[0] == HOOK for r in hooks(x)):
        need(x, "agent", "hook", "new_mail", "rm", HOOK)
    print("ask is taken off %s. Not put back: the tools %s; %s and the book stay."
          % (x, " and ".join(REPLACED), os.path.join(x, "agent", "ask")))


# ---- the tool

def line_of(a, key, required=True, longest=None):
    v = a.get(key)
    if v is None and not required:
        return None
    if not isinstance(v, str) or not v.strip() or any(unicodedata.category(c) == "Cc" for c in v) \
            or (longest and len(v) > longest):
        usage("%s needs %s, one line%s" % (a.get("op", "ask"), key, " of at most %d characters" % longest if longest else ""))
    return v


def said(o):
    """A line's answer for the model: one line, an option key with its text, and whose words when not the user's."""
    text = squeeze(o["answer"])
    for opt in o.get("options") or []:
        if opt.get("key") == o["answer"].strip():
            text = "%s (%s)" % (text, squeeze(opt.get("text", "")))
    if o["who"] not in ("user", "rule"):
        text += "  [not the user's answer: %s]" % o["who"]
    return text


def reach(me):
    """-> (the user node, who answers there); refused with "not asked" when there is none to ask."""
    u = user_node(me)
    if u is None:
        refuse("not asked: AOS_USER_KERNEL is not set and no kernel/procs/user is above " + me)
    if aos_cmd() is None:
        refuse("not asked: no aos: neither $AOS_HOME/bin/aos nor aos on PATH")
    who, why = who_answers(u, me)
    if who is None:
        refuse("not asked: no attention at %s: %s" % (u, why))
    return u, who


def attention(u, *words, stdin):
    rc, out = req(u, "attention", *words, stdin=stdin)
    if rc not in (0, TAKEN):
        print(out, flush=True)
        sys.exit(1 if rc in (124, 126, 127) else rc)
    return out


def ask(x, me, book, a):
    topic, item, kind = line_of(a, "topic"), a.get("item"), a.get("kind", "open")
    if not isinstance(item, dict) or not isinstance(item.get("title"), str) or not item["title"].strip():
        usage("ask needs item with a title")
    mark = line_of(a, "mark", False, MARK_MAX)
    u, _ = reach(me)
    try:
        collect(x)                              # an answer the hook has not taken in yet
    except OSError as e:
        print("ask: cannot take in earlier answers: %s" % e, file=sys.stderr)
    auth = a.get("reversible") is not True or auth_words(item)
    key = key_of(topic, kind, item)
    if not auth and kind in MEMORY_KINDS:
        try:
            known = live(book_read(book))
        except OSError as e:
            known = {}
            print("ask: the book %s cannot be read (%s), so this goes to the user" % (book, e))
        hit = known.get(key)
        if hit and not hit.get("auth") and hit["who"] in ("user", "rule"):
            print("[from memory n%d, answered %s; not an authorization]\n%s" % (hit["n"], hit.get("at"), hit["answer"]))
            return
        near = [o for o in known.values() if o["topic"] == topic and not o.get("auth")
                and o.get("kind") in MEMORY_KINDS and o["answer"]]       # not a "tell": nobody answered it
        if near and not a.get("new"):
            for o in sorted(near, key=lambda o: o["n"])[-HINTS:]:
                print("earlier n%d: %s -> %s" % (o["n"], squeeze(o["title"]), said(o)))
            print('not asked: if none settles it, call again with "new": true (an earlier answer is not an authorization)')
            return
    words = ["ask", "--from", me, "--topic", topic, "--kind", kind]
    for k in ("level", "by"):
        if a.get(k):
            words += ["--" + k, a[k]]
    out = attention(u, *words, stdin=json.dumps(item, ensure_ascii=False))
    print(out)
    iid = out.split()[-1] if out.split() else ""
    if re.match(r"^u[0-9]+$", iid):
        with open_of(x) as entries:
            k = "%s %s" % (u, iid)
            old = entries.get(k)
            if old and old["title"] == item["title"] and old["text"] == (item.get("text") or ""):
                old["auth"] = old["auth"] or auth           # attention gave the waiting one back
            else:
                entries[k] = {"u": u, "from": me, "book": book, "topic": topic, "kind": kind, "auth": auth, "key": key,
                              "title": item["title"], "text": item.get("text") or "", "options": options_of(item),
                              "mark": mark, "cwd": os.getcwd(), "done": None}
    if not auth and kind == "decide" and item.get("recommend"):
        print("you may go on with %s now; the question stays with the user, and another answer means going back"
              % item["recommend"])
    elif item.get("recommend"):
        print("do not act on the recommendation; wait for the answer letter")
    else:
        print("wait for the answer letter; go on only with work that does not depend on it")


def tell(me, book, a):
    topic, title, mark = line_of(a, "topic"), line_of(a, "title"), line_of(a, "mark", False, MARK_MAX)
    u, _ = reach(me)
    print(attention(u, "notify", "--from", me, "--level", "low", "--topic", topic,
                    stdin=json.dumps({"title": title}, ensure_ascii=False)))
    item = {"title": title}
    n = book_add(book, lambda lines: {
        "at": now_iso(), "key": key_of(topic, "tell", item), "topic": topic, "kind": "tell", "auth": auth_words(item),
        "title": title, "options": [], "answer": "", "who": "self", "item": None, "from": me, "cwd": os.getcwd(),
        "mark": mark, "fixes": None})
    print("told the user; kept as n%d" % n)


def ls(book, owner, topic):
    rows = sorted(live(book_read(book)).values(), key=lambda o: o["n"])
    rows = [o for o in rows if (owner or not o.get("auth")) and (not topic or o["topic"] == topic)]
    for o in rows:
        print("n%d\t%s\t%s\t%s%s -> %s" % (o["n"], o["topic"], o["who"], "[auth] " if o.get("auth") else "",
                                           squeeze(o["title"]), squeeze(o["answer"])))
    if not rows:
        print("nothing remembered")


def owners(me, book, a):
    op, n = a["op"], a.get("n")
    if op == "rule":
        topic, title, answer = line_of(a, "topic"), line_of(a, "title"), a.get("answer")
    else:
        answer = a.get("answer")
        if n is None:
            usage("%s needs n" % op)
    if op != "rm" and (not isinstance(answer, str) or not answer.strip() or len(answer) > LONGEST):
        usage("%s needs answer, at most %d characters" % (op, LONGEST))

    def make(lines):
        rows = {o["n"]: o for o in live(lines).values()}
        if op != "rule" and n not in rows:
            refuse("no live answer n%s (op ls lists them)" % n)
        if op == "rm":
            return {"rm": n, "at": now_iso()}
        if op == "fix":
            old = {k: v for k, v in rows[n].items() if k != "n"}
            return dict(old, at=now_iso(), answer=answer, who="rule", fixes=n, auth=bool(old.get("auth")) or auth_words(answer))
        item = {"title": title, "options": a.get("options") or []}
        kind, key = a.get("kind", "open"), key_of(topic, a.get("kind", "open"), item)
        same = [o["n"] for o in rows.values() if o["key"] == key]
        return {"at": now_iso(), "key": key, "topic": topic, "kind": kind, "auth": auth_words([item, answer]), "title": title,
                "options": options_of(item), "answer": answer, "who": "rule", "item": None, "from": me, "cwd": os.getcwd(),
                "mark": None, "fixes": same[-1] if same else None}

    new = book_add(book, make)
    if op == "rm":
        print("removed n%d" % n)
    else:
        line = next(o for o in book_read(book) if o["n"] == new)
        print("kept as n%d%s" % (new, "; it reads as an authorization, so no asker is ever given it" if line["auth"] else ""))


def seen(x):
    sys.stdin.read()            # which letters came does not matter: every open question is looked at
    collect(x)


def main(here, argv):
    toolio.start("ask")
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
        try:                    # the hook ends with 0 whatever happens: a failed new_mail hook has its letters
            seen(x)             # announced again
        except (Exception, SystemExit) as e:
            print("ask seen: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        return
    st, a = settings(argv), toolio.arguments(here)
    me = os.environ.get("AOS_AGENT_SELF", "")
    if not platpath.is_abs(me):
        toolio.die("SelfMissing", "AOS_AGENT_SELF is not set (an agent sets it when it runs its tools)")
    x = os.path.realpath(me)
    book = st["book"] or os.path.join(x, "agent", "ask", "answers.jsonl")
    op = a.setdefault("op", "ask")
    if op == "ask":
        ask(x, me, book, a)
    elif op == "tell":
        tell(me, book, a)
    elif op == "ls":
        ls(book, st["owner"], a.get("topic"))
    elif st["owner"]:
        owners(me, book, a)
    else:
        refuse("%s is only for the one who keeps the user's answers; this tool was added without --owner" % op)
