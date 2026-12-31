"""indexline: prints one entry of index_view as one line: link completes an index path, resolve and deref follow a $ref, text knows both forms of a description, line joins it."""
from aos_tool import jsondoc as aos_json
from aos_tool import mdpath as aos_mdpath
from aos_tool import refpath as aos_refpath
from aos_tool.indexmd import Bad, is_md, md_load, md_one


def link(where, value, key=None):
    """A path string written in an index -> its full form, ready for index_view's index argument; not a valid path = None. The rules are
    those of $ref, and so is the code (refpath.spot): left of # is the file system, from the folder of this JSON file; right of # is
    inside the JSON (#/ = the root of this file, #./ = the object the string is in, #../ = one level up).
    where = the place of the index table; key = which entry (its index field is meant), or none: where itself is the string (_index in
    a file). The object the string is in: for _index in a file, the object that holds _index; for an index field, that entry (_index/KEY)."""
    f, _, ptr = where.partition("#")
    toks = ptr[1:].split("/") if ptr.startswith("/") and ptr != "/" else []
    if key is not None:
        toks = toks + [key.replace("~", "~0").replace("/", "~1"), "index"]
    try:
        return aos_refpath.shown(*aos_refpath.spot(value, f, toks[:-1] if toks else None))
    except ValueError:
        return None


def entries(n):
    return "%d entr%s" % (n, "y" if n == 1 else "ies")


def text(v):
    """The two ways to write a text -> a string: a string as it is; an array of strings (at least one, all strings) joined by newlines; anything else = None (not a text)."""
    if isinstance(v, str):
        return v
    if isinstance(v, list) and v and all(isinstance(x, str) for x in v):
        return "\n".join(v)
    return None


def is_ref(v):
    return isinstance(v, dict) and "$ref" in v


def deref(where, here, ref):
    """{"$ref": path} -> (the value it points to, its (file, tokens)); path rules as in refpath.spot, from the folder of that index file.
    JSON is read through jsondoc, .md through mdpath. Raises Bad when it cannot be resolved."""
    try:
        path, toks = aos_refpath.spot(ref["$ref"], where.partition("#")[0], here)
    except ValueError as e:
        raise Bad("DirectiveBad", str(e)) from None
    toks = toks or []
    if is_md(path):
        text = md_load(path, path)
        try:
            return md_one(aos_mdpath.get(text, [x.replace("~1", "/").replace("~0", "~") for x in toks])), (path, toks)
        except aos_mdpath.Missing as e:
            raise Bad("PointerMissing", e.reason) from None
    try:                                                # what cannot be resolved is only marked on its line (exit 0)
        return aos_json.read(aos_json.Target(aos_refpath.shown(path, toks))), (path, toks)
    except aos_json.Failed as e:
        raise Bad(e.code, e.reason) from None


def resolve(key, entry, where):
    """An entry -> (the entry, (where, key) of its index field): a plain string = its description; when the entry or its description is
    {"$ref": ...} it is resolved: a string = the description, an object = the entry (its index field then counts from where that object is).
    Raises Bad when it cannot be resolved."""
    toks = where.partition("#")[2]
    toks = toks[1:].split("/") if toks.startswith("/") and toks != "/" else []
    me = toks + [key.replace("~", "~0").replace("/", "~1")]
    at = (where, key)
    for field in (None, "description"):
        ref = entry if field is None else (entry.get("description") if isinstance(entry, dict) else None)
        if not is_ref(ref):
            continue
        got, (path, rt) = deref(where, me + ([field] if field else []), ref)
        if isinstance(got, str) or (isinstance(got, list) and text(got) is not None and field):
            entry = dict(entry, description=got) if field else {"description": got}
        elif isinstance(got, dict):
            entry, at = got, (aos_refpath.shown(path, list(rt) + ["index"]), None)
        else:
            raise Bad("TargetBad", "it points to %s, not a description or an entry" % aos_json.kind(got))
    if isinstance(entry, str):
        entry = {"description": entry}
    return entry, at


def line(key, entry, where):
    """One line per entry: key TAB description, then TAB index: path when it has an index field (only shown, not followed). A bad index field,
    or a $ref that cannot be resolved (key TAB bad $ref (reason)), is marked on this line only; the other entries are printed as usual."""
    try:
        entry, (where, at_key) = resolve(key, entry, where)
    except Bad as e:
        return "%s\tbad $ref (%s)" % (key, e.reason.replace("\n", " "))
    desc = text(entry.get("description")) if isinstance(entry, dict) else None
    out = key if not isinstance(desc, str) else "%s\t%s" % (key, desc.replace("\r", " ").replace("\n", " ").replace("\t", " "))
    if not isinstance(entry, dict) or "index" not in entry:
        return out                                      # a broken entry, or one without a description: only the key
    to = link(where, entry["index"], at_key)
    if to is None:
        to = "bad (%s; must be a path string to another index: left of # is the file system, from the folder of this JSON file (sub/_index.json, ../a.json#/_index); right of # is inside JSON: #/a/_index from the root of this file, #./a/_index from the object holding this string, #../ one level up)" % (
            "not a path" if isinstance(entry["index"], str) else aos_json.kind(entry["index"]))
    return "%s%s\tindex: %s" % (out, "" if isinstance(desc, str) else "\t", to)
