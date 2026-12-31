"""mdpath: reads markdown, by the structure it already has, as JSON values: one part by its path (get), the names at one level (ls), or all of it as a tree (tree).

Nothing is added to the markdown to make it addressable. Paths are RFC 6901 tokens (~0 and ~1 already undone). In the range of a
heading a token is looked up in this order:
1. `_`: the heading's own text, before its first subheading (a reserved key).
2. A heading: the first with that title anywhere in the range, whatever its level; an exact match first, else ASCII case is ignored.
3. A number: that item of the first list in the own text; only without a list, that row of the first table.
4. A key of that list: an item `key: value` makes the list a dictionary.
A table is an array of rows, row first, then column; its cells are always strings, an empty one is "". With both a list and a table,
only the list counts. A section that is nothing but one ```json block is that JSON, and the path goes on inside it.
Standard library only; reads no file and never writes markdown."""
from aos_tool.mdblock import *     # FENCE HEAD ITEM SEP INT, Missing, and the modules json, re
from aos_tool.mdblock import (_lines, _fenced, _title, _heads, _text, _same, _pick, _indent, _list, _colon_end, _key,
                             _cells, _table, _json_block)


class _Scope:
    """The range of a heading (root = the whole text): lines = all lines, a..b = the lines of this section, level = its level (root = 0)."""
    def __init__(self, lines, heads, a, b, level):
        self.lines, self.heads, self.a, self.b, self.level = lines, heads, a, b, level

    def inner(self):
        return [h for h in self.heads if (self.a < h[0] if self.level else self.a <= h[0]) and h[0] < self.b and h[1] > self.level]

    def body(self):
        first = self.a + (1 if self.level else 0)
        subs = self.inner()
        return self.lines[first:subs[0][0] if subs else self.b]

    def direct(self):
        """The direct subsections (not those inside them)."""
        out, skip = [], -1
        for h in self.inner():
            if h[0] >= skip:
                out.append(h)
                skip = self.end(h)
        return out

    def end(self, h):
        return next((x[0] for x in self.heads if x[0] > h[0] and x[0] < self.b and x[1] <= h[1]), self.b)

    def child(self, tok):
        subs = self.inner()
        i = _pick([h[2] for h in subs], tok)
        if i < 0:
            return None
        return _Scope(self.lines, self.heads, subs[i][0], self.end(subs[i]), subs[i][1])

    def json(self):
        if not self.level or self.inner():
            return False, None
        return _json_block(self.body())

    def value(self):
        if not self.level:
            return "\n".join(self.lines)
        ok, v = self.json()
        return v if ok else _text(self.lines[self.a:self.b], lead=False)


def _block_step(lines, tok, skip_first):
    """One step down in a text (own text, list item, value of a key) -> ("item", lines), ("value", lines), ("row", cells) or None."""
    rest = lines[1:] if skip_first else lines
    items = _list(rest)
    if INT.match(tok):
        n = int(tok)
        if items is not None:
            return ("item", items[n]) if n < len(items) else None
        rows = _table(rest)
        if rows is not None and n < len(rows):
            return ("row", rows[n])
        return None
    if items is None:
        return None
    keyed = [(_key(it[0]), it) for it in items]
    keyed = [(k, it) for k, it in keyed if k]
    i = _pick([k[0] for k, _it in keyed], tok)
    if i < 0:
        return None
    (key, rest1), it = keyed[i]
    return ("value", ([rest1] if rest1 else []) + it[1:])


def _block_text(lines):
    return _text(lines).rstrip("\n")


def _json_step(v, tok):
    if isinstance(v, dict) and tok in v:
        return True, v[tok]
    if isinstance(v, list) and INT.match(tok) and int(tok) < len(v):
        return True, v[int(tok)]
    return False, None


def _walk(text, toks):
    """Walk to the end -> (kind, thing): scope, body, item, value, row, json. Raises Missing when a step is not there."""
    lines = _lines(text)
    kind, at = "scope", _Scope(lines, _heads(lines), 0, len(lines), 0)
    for n, tok in enumerate(toks):
        nxt = None
        if kind == "scope":
            ok, v = at.json()
            if tok == "_":
                nxt = ("body", at.body())
            elif ok:
                found, v2 = _json_step(v, tok)
                nxt = ("json", v2) if found else None
            else:
                sub = at.child(tok)
                nxt = ("scope", sub) if sub is not None else _block_step(at.body(), tok, False)
        elif kind in ("body", "item", "value"):
            nxt = _block_step(at, tok, kind == "item")
        elif kind == "row":
            nxt = ("json", at[int(tok)]) if INT.match(tok) and int(tok) < len(at) else None
        elif kind == "json":
            found, v2 = _json_step(at, tok)
            nxt = ("json", v2) if found else None
        if nxt is None:
            here = "/" + "/".join(t.replace("~", "~0").replace("/", "~1") for t in toks[:n]) if n else "the document"
            names = _names(kind, at)
            raise Missing("%s has no %s%s" % (here, tok, " (it has: %s)" % ", ".join(names[:20]) if names else " (nothing to go into)"))
        kind, at = nxt
    return kind, at


def _names(kind, at):
    """The names under this part (for ls and for error messages)."""
    if kind == "scope":
        ok, v = at.json()
        if ok:
            return _names("json", v)
        body = at.body()
        return (["_"] if _text(body) else []) + [h[2] for h in at.direct()] + _block_names(body, False)
    if kind in ("body", "item", "value"):
        return _block_names(at, kind == "item")
    if kind == "row":
        return [str(i) for i in range(len(at))]
    if isinstance(at, dict):
        return list(at)
    if isinstance(at, list):
        return [str(i) for i in range(len(at))]
    return []


def _block_names(lines, skip_first):
    rest = lines[1:] if skip_first else lines
    items = _list(rest)
    if items is not None:
        return [(_key(it[0]) or (str(i),))[0] for i, it in enumerate(items)]
    rows = _table(rest)
    return [str(i) for i in range(len(rows))] if rows is not None else []


def get(text, toks):
    """The value at toks in this markdown text: a text, an array of strings (a table row) or a JSON value (a json block). No toks = the whole text."""
    kind, at = _walk(text, list(toks))
    if kind == "scope":
        return text if not toks else at.value()
    if kind == "body":
        return _text(at)
    if kind in ("item", "value"):
        return _block_text(at)
    return at


def ls(text, toks):
    """The names under that part, in order: `_` (when the own text is not empty), the direct subsections, then the items of the list
    (key, or number without one) or the row numbers of the table; a json block gives its keys."""
    return _names(*_walk(text, list(toks)))


def tree(text):
    """All of it as one JSON tree: a heading is a key; without subsections it is its own text (or its JSON), with them an object
    (`_` holds the own text, if any). Of headings with the same title only the first is kept."""
    lines = _lines(text)

    def build(sc):
        subs = sc.direct()
        ok, v = sc.json()
        if ok:
            return v
        own = _text(sc.body())
        if not subs and sc.level:
            return own
        out = {"_": own} if own else {}
        for h in subs:
            if h[2] != "_" and h[2] not in out:         # a heading named `_` cannot be reached (reserved)
                out[h[2]] = build(_Scope(sc.lines, sc.heads, h[0], sc.end(h), h[1]))
        return out
    return build(_Scope(lines, _heads(lines), 0, len(lines), 0))


def split(path):
    """`FILE#/POINTER` -> (file, tokens); no # = the whole file. Raises ValueError when the pointer does not start with /."""
    f, sep, ptr = path.partition("#")
    if not sep or ptr in ("", "/"):
        return f, []
    if not ptr.startswith("/"):
        raise ValueError("after # the pointer must start with /")
    return f, [t.replace("~1", "/").replace("~0", "~") for t in ptr[1:].split("/")]
