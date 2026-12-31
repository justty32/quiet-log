"""index: the body of index_view: shows a node through an index (a view of it), one line per entry, "key TAB description"; where an index lives is written only in spot().

It is a view only: to change an index, use the JSON tools. It prints what the index says and nothing more: it does not check that
the described things exist, adds no types or sizes, does not search upwards and does not interpret the keys.
Three ways to call it: path alone = the natural index of that node; index alone = that index; both = the natural one with the given
one laid over it.
The natural index has two places: `index` inside _metainfo is the base, and a separate _index is laid over it. So there can be three
layers; a later one wins, and always replaces a whole entry.
JSON is read through jsondoc, and its errors are printed as they are. `[no index]`, `[no entry]`, `[more]` and `[index link]` exit 0.
An entry may have an `index` field, and _index inside a JSON file may be a string: both are paths to another index. They are only
shown, never followed. The rules for such paths are those of $ref (refpath.spot), used only in link().
A description is a string or an array of strings, one per line: only text() knows this.
An entry may also be a plain string (= its description) or {"$ref": path}, which is resolved before printing: only in resolve().
Markdown: a folder's _index.md (the whole file as a list of `key: value` items) is read only when it has no _index.json. For a node
that is a .md file or x.md#/heading the natural index is the list under the heading _index (or index) in that range. The index
argument may also point into markdown, at a json block holding an object or at such a list. Markdown is read through mdpath, only
in the md_*() functions of indexmd.
Relative paths count from the cwd; error lines go to stdout."""
import json
import os

from aos_tool import jsondoc as aos_json
from aos_tool import mdpath as aos_mdpath
from aos_tool import refpath as aos_refpath
from aos_tool import toolio as tool_io
from aos_tool.indexmd import *     # Bad, is_md, md_load, md_text, md_kind, md_table, md_one, MD_SHAPE, md_index, md_natural
from aos_tool.indexline import *     # link, entries, text, is_ref, deref, resolve, line
from aos_tool.layer import platpath

NAME = "index_view"
VIEW_NOT_FACTS = "An index is a view, not a listing: use ls or json_ls to see what is really there."


def spot(t):
    """node -> the two places of its natural index (inside, outside). Only this function knows the names _metainfo and _index."""
    if not t.ptr and os.path.isdir(t.real):             # a folder: the index key of DIR/_metainfo.json, and all of DIR/_index.json
        return os.path.join(t.file, "_metainfo.json") + "#/index", os.path.join(t.file, "_index.json")
    return t.shown(t.ptr + "/_metainfo/index"), t.shown(t.ptr + "/_index")   # a whole JSON file: FILE#/_index; an object inside it: FILE#/PTR/_index


def read(t):
    """Read one value; when that fails, print the error line with jsondoc's code and reason."""
    try:
        return aos_json.read(t)
    except aos_json.Failed as e:
        tool_io.die(e.code, e.reason)


SHAPE = "an index must be a JSON object {KEY: {\"description\": ...}}, or (as _index inside a JSON file) a path string to another index"


def table(t, shown):
    """An index given explicitly: an object = the table; a string that is a valid path = a link (not followed); anything else = IndexBad.
    In markdown: a json block holding an object, or a `key: value` list."""
    if is_md(t.file):
        return md_index(md_text(t), t.toks, shown)
    v = read(t)
    return checked(v, shown)


def checked(v, where):
    if isinstance(v, dict) or (isinstance(v, str) and link(where, v) is not None):
        return v
    tool_io.die("IndexBad", "%s is %s; %s" % (where, "a string that is not a path" if isinstance(v, str) else aos_json.kind(v), SHAPE))


def whole(where):
    """The content of a whole file; not there = None, cannot be read = jsondoc's error."""
    it = aos_json.Target(where)
    return read(it) if os.path.exists(it.real) else None


def dig(v, keys, where, text=False):
    """Go down v along keys; something on the way is no object or lacks the key = None (nothing at this place); what is found is no
    object = IndexBad, naming the place. text: _index inside a file may also be a path string to another index; a folder's _index.json may not."""
    for k in keys:
        if not isinstance(v, dict) or k not in v:
            return None
        v = v[k]
    if text:
        return checked(v, where)
    if not isinstance(v, dict):
        tool_io.die("IndexBad", "%s is %s; an index must be a JSON object {KEY: {\"description\": ...}}" % (where, aos_json.kind(v)))
    return v


def soft(meta, name):
    """The index inside _metainfo -> (table or None, a sentence when it was skipped or None). A broken _metainfo must not make index_view
    fail for that folder: no _metainfo or no index in it = (None, None); either of them no object = skipped, no error."""
    if meta is None:
        return None, None
    if not isinstance(meta, dict):
        return None, "%s is not an object, skipped" % name
    if "index" not in meta:
        return None, None
    if not isinstance(meta["index"], dict):
        return None, "%s index is not an object, skipped" % name
    return meta["index"], None


def meta_file(where):
    """The whole _metainfo.json of a folder; not there = None, cannot be read = NO (the caller turns that into the sentence that it was skipped). Never an error."""
    it = aos_json.Target(where)
    try:
        with aos_json.open_plain(it.real) as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, aos_json.Failed):
        return NO


NO = object()


def natural(path):
    """The natural index: ([(place, table)...] of the layers there are, inside first; the sentence when there is none; a hint about the
    level above or None; the sentence about what was skipped or None). The node itself missing or not JSON = jsondoc's error.
    The hint says how to ask the index one level up about this node; the tool does not search upwards itself. The sentence for "none"
    names only the separate _index. A broken _metainfo is skipped and mentioned in the head line; a broken separate _index is an error."""
    t = aos_json.Target(path)
    if is_md(t.file) and not os.path.isdir(t.real):
        return md_natural(t)
    inside, outside = spot(t)
    if t.ptr:
        up, item = t.shown(t.parent_ptr()), t.toks[-1]
    else:
        bare = t.file.rstrip(platpath.SEPS) or t.file
        up, item = os.path.dirname(bare) or ".", os.path.basename(bare)
    about = 'What the index of %s says about it: {"path": "%s", "key": "%s"}' % (up, up, item)
    if not t.ptr and os.path.isdir(t.real):             # a folder: both are files (of the inside one, its index key)
        m = meta_file(inside.rsplit("#", 1)[0])
        mine, skipped = (None, "_metainfo.json could not be read, skipped") if m is NO else soft(m, "_metainfo.json")
        o = whole(outside)
        found = [(inside, mine), (outside, None if o is None else dig(o, [], outside))]
        alt = os.path.join(t.file, "_index.md")         # _index.md only when there is no _index.json; with one the markdown is not looked at
        if o is None and os.path.isfile(alt):
            found[1] = (alt, md_index(md_text(aos_json.Target(alt)), [], alt))
    else:
        node = read(aos_json.Target(t.shown()))
        if not isinstance(node, dict):
            if not t.ptr:
                item += "#"
            return [], ("%s is %s, it cannot hold _index. Entries about its items may sit in a parent's index (keys like %s/0): try index_view %s"
                        % (t.shown(), aos_json.kind(node), item, up)), None, None
        mine, skipped = soft(node.get("_metainfo"), "_metainfo")
        found = [(inside, mine), (outside, dig(node, ["_index"], outside, text=True))]
    layers = [(w, v) for w, v in found if v is not None]
    if not layers:
        return [], "%s does not exist" % outside, about, skipped
    return layers, None, None, skipped


def main(here):
    """Called by index_view's .exec; here = the tool's own folder (its tooldef.json checks the arguments). A badly written path (jsondoc.Failed) becomes an error line."""
    tool_io.start(NAME)
    args = tool_io.arguments(here)
    try:
        view(args)
    except aos_json.Failed as e:
        tool_io.die(e.code, e.reason)


def view(args):
    given = [k for k in ("path", "index") if k in args]
    if not given:
        tool_io.die("ArgumentsBad", "give path (a node), index (one index table), or both")
    for k in given + (["key"] if "key" in args else []):
        if not isinstance(args[k], str) or not args[k]:
            tool_io.die("ArgumentsBad", "%s must be a non-empty string" % k)
    offset = args.get("offset", 0)
    if type(offset) is not int or offset < 0:
        tool_io.die("ArgumentsBad", "offset must be a non-negative integer")
    cap = aos_json.limit(args, "limit", aos_json.MAX_ITEMS)
    layers, missing, about, skipped = [], None, None, None
    if "path" in args:
        layers, missing, about, skipped = natural(args["path"])
    if "index" in args:
        layers = layers + [(args["index"], table(aos_json.Target(args["index"]), args["index"]))]
    if not layers:
        print("[no index] %s. %s%s" % (missing, about + ". " if about else "", VIEW_NOT_FACTS))
        return
    links = [(w, link(w, v)) for w, v in layers if isinstance(v, str)]
    layers = [(w, v) for w, v in layers if isinstance(v, dict)]
    if not layers:                                      # only links: print the paths, do not follow them
        print("\n".join('[index link] %s points to %s (not followed; to read it: {"index": "%s"})' % (w, to, to) for w, to in links))
        return
    rows = {}
    for w, v in layers:
        rows.update((k, (e, w)) for k, e in v.items())  # on the same key the later layer's whole entry wins; keys keep the order of the earlier layer, new ones come after
    names = [w for w, _ in layers]
    head = names[0] if len(names) == 1 else "%s (on the same key %s wins)" % (
        " + ".join(names), names[-1] if len(names) == 2 else "the later one")
    head = "[index] %s, %s" % (head, entries(len(rows)))
    if missing and "index" in args:
        head += " (natural index: %s)" % missing
    for w, to in links:
        head += " (%s points to %s, not followed)" % (w, to)
    if skipped:
        head += " (%s)" % skipped                       # a broken _metainfo is only skipped; the head line says so (without an absolute path)
    out = [head]
    if "key" in args:
        k = args["key"]
        out.append(line(k, *rows[k]) if k in rows else "[no entry] %s" % k)
    else:
        lines = [line(k, e, w) for k, (e, w) in rows.items()]
        out += aos_json.page(lines, len(lines), offset, cap)
    print("\n".join(out))
