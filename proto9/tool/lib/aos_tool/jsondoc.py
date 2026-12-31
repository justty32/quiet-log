"""jsondoc: reads one value of a JSON or markdown file, given as `FILE#/POINTER`, for json_get, json_ls and index_view.

The output: a value is one line of compact JSON, or `[too big]`; a listing starts with a line of type and size, then one line per
child, then `[more]`. It only reads; a $ref or any other directive in the file is not followed.
Paths: `x.json` is the whole file, `x.json#/a/0` follows RFC 6901; a relative path counts from the cwd.
A .md file is read through mdpath (headings are keys; the rules are at the top of mdpath.py)."""
import io
import json
import os
import stat

from aos_tool import fsguard, mdpath, toolio
from aos_tool.layer import platfile

MAX_BYTES, MAX_ITEMS = 8000, 200
FILE_MAX = 1 << 20      # read at most 1 MiB of a file; a bigger one is refused, with a hint to read_file, which has pages


class Failed(Exception):
    """Cannot be read: code is the error code, reason one English sentence."""
    def __init__(self, code, reason):
        super().__init__(code, reason)
        self.code, self.reason = code, reason


class Target:
    """A path cut into the file (as given), the pointer ("" = the whole file) and the tokens."""
    def __init__(self, path):
        cut = path.find("#")
        self.file, ptr = (path, "") if cut < 0 else (path[:cut], path[cut + 1:])
        if not self.file:
            raise Failed("PointerBad", "%s: no file name before # (write FILE#/POINTER, e.g. cfg.json#/a)" % path)
        if cut >= 0 and not ptr.startswith("/"):
            raise Failed("PointerBad", "%s: after # the pointer must start with / (FILE alone is the whole file)" % path)
        self.ptr = ptr
        self.real = self.file
        self.toks = [t.replace("~1", "/").replace("~0", "~") for t in ptr[1:].split("/")] if ptr else []

    def shown(self, ptr=None):
        ptr = self.ptr if ptr is None else ptr
        return self.file + ("#" + ptr if ptr else "")

    def parent_ptr(self):
        return self.ptr[:self.ptr.rfind("/")]


def esc(key):
    return key.replace("~", "~0").replace("/", "~1")


def open_plain(file):
    """Open a plain file for reading (UTF-8 text), following links. Anything else (a fifo, /dev/zero, a socket ...) is refused before it is
    opened, and a file over FILE_MAX before it is read, as Failed FileBad: reading them could hang or eat all memory. It is opened with O_NONBLOCK
    and checked again by fstat, so a fifo put there between stat and open does not hang either. Not there = FileNotFoundError."""
    def refuse(mode):
        if stat.S_ISDIR(mode):
            return Failed("FileBad", "%s is a directory" % file)
        return Failed("FileBad", "%s is a %s, not a plain file; only plain files are read" % (file, fsguard.kind(mode)))
    st = os.stat(file)
    if not stat.S_ISREG(st.st_mode):
        raise refuse(st.st_mode)
    try:
        f = platfile.open_plain(file, follow=True)
    except OSError as e:
        if e.errno not in platfile.NOT_PLAIN:
            raise
        raise refuse(os.stat(file).st_mode) from None
    try:
        st = os.fstat(f.fileno())
        if st.st_size > FILE_MAX:
            raise Failed("FileBad", "%s is %d bytes, more than %d (1 MiB) read whole; read it a part at a time with read_file"
                         % (file, st.st_size, FILE_MAX))
        return io.TextIOWrapper(io.BufferedReader(f), encoding="utf-8")
    except BaseException:
        f.close()
        raise


def load(file):
    """("md", the text) or ("json", the value). A first line with #! is skipped, so a JSON file can be an entry point."""
    try:
        with open_plain(file) as f:
            text = f.read()
    except FileNotFoundError:
        raise Failed("FileMissing", "file not found: %s" % file) from None
    except (OSError, UnicodeDecodeError) as e:
        raise Failed("FileBad", "cannot read %s: %s" % (file, getattr(e, "strerror", None) or type(e).__name__)) from None
    if file.endswith(".md"):
        return "md", text
    if text.startswith("#!"):
        text = text.partition("\n")[2]
    try:
        return "json", json.loads(text)
    except ValueError:
        raise Failed("FileBad", "%s is not JSON" % file) from None


def walk(v, toks, t):
    """Go down a JSON value along the tokens; where that ends, raise PointerMissing (it says at which level, and what is there)."""
    for n, tok in enumerate(toks):
        here = "/" + "/".join(esc(x) for x in toks[:n]) if n else "the document"
        if isinstance(v, dict):
            if tok not in v:
                names = list(v)
                raise Failed("PointerMissing", "no such pointer: %s (%s has no key %s%s)" % (
                    t.shown(), here, json.dumps(tok, ensure_ascii=False),
                    "; it has: " + ", ".join(names[:20]) if names else "; it is an empty object"))
            v = v[tok]
        elif isinstance(v, list):
            if not (tok == "0" or (tok.isdigit() and tok[0] != "0")) or int(tok) >= len(v):
                raise Failed("PointerMissing", "no such pointer: %s (%s is an array of %d items; %s is not an index of it)"
                             % (t.shown(), here, len(v), tok))
            v = v[int(tok)]
        else:
            raise Failed("PointerMissing", "no such pointer: %s (%s is %s, nothing to go into)" % (t.shown(), here, kind(v)))
    return v


def read(t, ptr=None):
    """The value at t (or at another pointer ptr of the same file)."""
    toks = t.toks if ptr is None else [x.replace("~1", "/").replace("~0", "~") for x in ptr[1:].split("/")] if ptr else []
    what, doc = load(t.real)
    if what == "md":
        try:
            return mdpath.get(doc, toks)
        except mdpath.Missing as e:
            raise Failed("PointerMissing", "no such pointer: %s (%s)" % (t.shown(ptr), e.reason)) from None
    return walk(doc, toks, t)


def compact(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def kind(v):
    return ("null" if v is None else "boolean" if isinstance(v, bool) else "number" if isinstance(v, (int, float))
            else "string" if isinstance(v, str) else "array" if isinstance(v, list) else "object")


def size(v):
    """Type and natural length (keys of an object, items of an array, chars of a string); a plain value is shown itself."""
    n = {"object": "key", "array": "item", "string": "char"}.get(kind(v))
    return "%d %s%s" % (len(v), n, "" if len(v) == 1 else "s") if n else compact(v)


def columns(v):
    """The columns of long: type TAB size (and one more, bytes, for containers and strings)."""
    out = kind(v) + "\t" + size(v)
    if isinstance(v, (dict, list, str)):
        out += "\t%d bytes" % len(compact(v).encode())
    return out


def page(lines, total, offset, cap, hint=None):
    """One page of the lines, and the `[more]` line."""
    shown = lines[offset:offset + cap]
    if offset + cap < total:
        shown.append("[more] %d to %d of %d shown; %s" % (offset, offset + len(shown) - 1, total,
                                                       hint or 'next: "offset": %d' % (offset + cap)))
    return shown


def limit(args, key, default):
    if key not in args:
        return default
    if type(args[key]) is not int or args[key] < 1:
        toolio.die("ArgumentsBad", "%s must be a positive integer" % key)
    return args[key]


def members(v, ptr):
    if isinstance(v, dict):
        return [(ptr + "/" + esc(k), x) for k, x in v.items()]
    if isinstance(v, list):
        return [(ptr + "/" + str(i), x) for i, x in enumerate(v)]
    return []


def rows_of(v, ptr, depth, long, rows):
    """The lines of json_ls: descendants down to depth, parents first, each as the pointer relative to the listed value (`states/think/next`)."""
    for p, x in members(v, ptr):
        rows.append(p[1:] + ("\t" + columns(x) if long else ""))
        if depth > 1:
            rows_of(x, p, depth - 1, long, rows)


def md_rows(text, toks, ptr, depth, long, rows):
    """The lines for markdown: the names under that part (mdpath.ls), their values by mdpath.get; below that, text goes on as markdown and a json value as JSON."""
    for name in mdpath.ls(text, toks):
        sub, p = toks + [name], ptr + "/" + esc(name)
        try:
            x, got = mdpath.get(text, sub), True
        except mdpath.Missing:
            x, got = None, False
        rows.append(p[1:] + ("\t" + columns(x) if long and got else ""))
        if depth > 1 and got:
            if isinstance(x, (dict, list)):
                rows_of(x, p, depth - 1, long, rows)
            elif isinstance(x, str):
                md_rows(text, sub, p, depth - 1, long, rows)


def do_get(args, t):
    v = read(t)
    text = compact(v)
    cap = limit(args, "max_bytes", MAX_BYTES)
    if args.get("full") or len(text.encode()) <= cap:
        return text
    return ('[too big] %s, %s, %d bytes (max_bytes %d). List it: json_ls %s. Or get a deeper path, or give "full": true.'
            % (kind(v), size(v), len(text.encode()), cap, t.shown()))


def do_ls(args, t):
    offset, depth = args.get("offset", 0), args.get("depth", 1)
    if type(offset) is not int or offset < 0:
        toolio.die("ArgumentsBad", "offset must be a non-negative integer")
    if type(depth) is not int or depth < 1:
        toolio.die("ArgumentsBad", "depth must be a positive integer")
    cap, long = limit(args, "limit", MAX_ITEMS), bool(args.get("long"))
    what, doc = load(t.real)
    v = read(t)
    if what == "md" and isinstance(v, str):
        names = mdpath.ls(doc, t.toks)
        if names:                                        # there are names under this markdown text: list it as an object
            rows = []
            md_rows(doc, t.toks, "", depth, long, rows)
            head = "object, %d key%s" % (len(names), "" if len(names) == 1 else "s")
            return "\n".join([head] + page(rows, len(rows), offset, cap))
    head = kind(v) + (", " if isinstance(v, (dict, list, str)) else " ") + size(v)
    if isinstance(v, list) and v:
        head += " (index 0..%d)" % (len(v) - 1)
    if not isinstance(v, (dict, list)):
        return head
    rows = []
    rows_of(v, "", depth, long, rows)
    return "\n".join([head] + page(rows, len(rows), offset, cap))


def main(op, here):
    """Called by the .exec of json_get and json_ls: op = get or ls, here = the tool's own folder (its tooldef.json checks the arguments)."""
    toolio.start("json_" + op)
    args = toolio.arguments(here)
    try:
        t = Target(args["path"])
        print({"get": do_get, "ls": do_ls}[op](args, t))
    except Failed as e:
        toolio.die(e.code, e.reason)
