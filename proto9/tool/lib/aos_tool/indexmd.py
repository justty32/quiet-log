"""indexmd: how index_view reads markdown: the whole text (md_load, md_text), one part of it as an index table (md_table, md_index), and the natural index of a .md node (md_natural)."""
from aos_tool import jsondoc
from aos_tool import mdpath as aos_mdpath
from aos_tool import toolio as tool_io


class Bad(Exception):
    """Cannot be read (markdown or a $ref): code is the error code, reason one English sentence."""
    def __init__(self, code, reason):
        super().__init__(code, reason)
        self.code, self.reason = code, reason


def is_md(f):
    return f.endswith(".md")


def md_load(real, shown):
    """The whole text of a markdown file; not there = Bad(FileMissing), cannot be read = Bad(FileBad)."""
    try:
        with jsondoc.open_plain(real) as f:
            return f.read()
    except jsondoc.Failed as e:
        raise Bad(e.code, e.reason) from None
    except FileNotFoundError:
        raise Bad("FileMissing", "%s does not exist" % shown) from None
    except IsADirectoryError:
        raise Bad("FileBad", "%s is a folder, not a markdown file" % shown) from None
    except (OSError, UnicodeDecodeError) as e:
        raise Bad("FileBad", "%s cannot be read (%s)" % (shown, getattr(e, "strerror", None) or type(e).__name__)) from None


def md_text(t):
    try:
        return md_load(t.real, t.file)
    except Bad as e:
        tool_io.die(e.code, e.reason)


def md_kind(text, toks):
    """What kind of part this is (scope = the range of a heading; body, item, value, row, json); not found: raises aos_mdpath.Missing."""
    return aos_mdpath._walk(text, list(toks))[0]


def md_table(text, toks):
    """A part of the markdown as an index table: a json block holding an object is the table; a list with `key: value` items is
    {key: value}, and for the range of a heading its own text (`_`) is looked at; neither = None. Not found: raises Missing."""
    v = aos_mdpath.get(text, toks)
    if isinstance(v, dict):
        return v
    if not isinstance(v, str):
        return None
    base = list(toks) + (["_"] if md_kind(text, toks) == "scope" else [])
    names = [n for n in aos_mdpath.ls(text, base) if not aos_mdpath.INT.match(n)]   # items without a key have only a number: left out
    if not names:
        return None
    out = {}
    for n in names:
        if n not in out:                                # a key given twice: the first one counts (as in mdpath)
            out[n] = md_one(aos_mdpath.get(text, base + [n]))
    return out


def md_one(v):
    """The newline at the end of a text read from markdown is not part of the sentence (no trailing space when printed on one line)."""
    return v.rstrip("\n") if isinstance(v, str) else v


MD_SHAPE = "in markdown an index is a ```json block holding an object, or a list of `key: value` items"


def md_index(text, toks, where):
    """A part of the markdown given explicitly as an index: not found = PointerMissing, not a table = IndexBad."""
    try:
        tab = md_table(text, toks)
    except aos_mdpath.Missing as e:
        tool_io.die("PointerMissing", "%s: %s" % (where, e.reason))
    if tab is None:
        tool_io.die("IndexBad", "%s is not an index; %s" % (where, MD_SHAPE))
    return tab


def md_natural(t):
    """The node is a .md file or x.md#/heading: its natural index is the heading _index in that range (index when there is none). Returns the same as natural()."""
    text = md_text(t)
    try:
        here = md_kind(text, t.toks)
    except aos_mdpath.Missing as e:
        tool_io.die("PointerMissing", "%s: %s" % (t.shown(), e.reason))
    if here == "scope":
        for name in ("_index", "index"):
            try:
                if md_kind(text, t.toks + [name]) != "scope":
                    continue
            except aos_mdpath.Missing:
                continue
            where = t.shown(t.ptr + "/" + name)
            return [(where, md_index(text, t.toks + [name], where))], None, None, None
    return [], ("%s has no heading _index or index (to see its headings: json_ls %s)" % (t.shown(), t.shown())), None, None
