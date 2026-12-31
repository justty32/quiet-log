"""mdblock: the line-by-line parts mdpath is made of: fences, headings, lists, `key: value`, tables, and a section that is only one ```json block; how to walk headings is in mdpath.py."""
import json
import re

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HEAD = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*))?$")
ITEM = re.compile(r"^( *)([-*+]|[0-9]{1,9}[.)])(?:( +)(.*))?$")
SEP = re.compile(r"^[ \t]*\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
INT = re.compile(r"^(0|[1-9][0-9]*)$")


class Missing(LookupError):
    """The path points to nothing. reason is one English sentence (the caller puts its own error code before it, e.g. PointerMissing)."""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _lines(text):
    return [l[:-1] if l.endswith("\r") else l for l in text.split("\n")]


def _fenced(lines):
    """For each line, whether it is in a code block (the two fence lines count as in it)."""
    out, mark = [], None
    for l in lines:
        m = FENCE.match(l)
        if mark is None:
            if m:
                mark = m.group(1)
                out.append(True)
            else:
                out.append(False)
        else:
            out.append(True)
            s = l.strip()
            if m and s[0] == mark[0] and len(m.group(1)) >= len(mark) and not s.strip(mark[0]):
                mark = None
    return out


def _title(rest):
    t = (rest or "").strip()
    cut = t.rstrip("#")
    if cut != t and (not cut or cut[-1] in " \t"):
        t = cut.rstrip()
    return t


def _heads(lines):
    """[(line number, level, title)], without those in code blocks."""
    inside, out = _fenced(lines), []
    for i, l in enumerate(lines):
        if not inside[i]:
            m = HEAD.match(l)
            if m:
                out.append((i, len(m.group(1)), _title(m.group(2))))
    return out


def _text(lines, lead=True):
    """Some lines -> one text: no blank lines at the ends (lead = False keeps those at the start), and one newline at the end when there is any text."""
    a, b = 0, len(lines)
    while b > a and not lines[b - 1].strip():
        b -= 1
    while lead and a < b and not lines[a].strip():
        a += 1
    return "\n".join(lines[a:b]) + "\n" if b > a else ""


def _same(a, b):
    return a.lower() == b.lower() if a.isascii() and b.isascii() else a == b


def _pick(names, tok):
    """Where in names the first one equal to tok is; else the first that is equal when ASCII case is ignored; else -1."""
    for i, n in enumerate(names):
        if n == tok:
            return i
    for i, n in enumerate(names):
        if _same(n, tok):
            return i
    return -1


def _indent(l):
    return len(l) - len(l.lstrip(" "))


def _list(lines):
    """The first list in these lines -> [the lines of each item, without marker and indent]; none = None."""
    inside = _fenced(lines)
    start = next((i for i, l in enumerate(lines) if not inside[i] and ITEM.match(l) and _indent(l) <= 3), None)
    if start is None:
        return None
    base = _indent(lines[start])
    items, cur, width = [], None, 0
    i = start
    while i < len(lines):
        l = lines[i]
        m = None if inside[i] else ITEM.match(l)
        if m and len(m.group(1)) == base:
            width = base + len(m.group(2)) + (len(m.group(3)) if m.group(3) and m.group(4) else 1)
            cur = [m.group(4) or ""]
            items.append((cur, width))
        elif inside[i] or not l.strip() or _indent(l) > base:
            cur.append(l[min(width, _indent(l)):] if l.strip() else "")
        elif i > start and lines[i - 1].strip() and not HEAD.match(l) and not (m and len(m.group(1)) < base):
            cur.append(l.lstrip(" "))                   # goes on from a line with text, without an indent
        else:
            break
        i += 1
    out = []
    for cur, _w in items:
        while len(cur) > 1 and not cur[-1].strip():
            cur.pop()
        out.append(cur)
    return out


def _colon_end(after):
    """What follows an ASCII colon: only the end of the line or a space makes it a separator, also after `**` (`**key:** value`)."""
    if after.startswith("**"):
        after = after[2:]
    return not after or after[0] in " \t"


def _key(first):
    """The first line of a list item -> (key, the text after the colon) or None. The colon is ASCII before a space or the end of the line, or full-width; one in backticks does not count."""
    tick, pos = False, -1
    for i, c in enumerate(first):
        if c == "`":
            tick = not tick
        elif not tick and (c == "\uff1a" or (c == ":" and _colon_end(first[i + 1:]))):
            pos = i
            break
    if pos < 0:
        return None
    key, rest = first[:pos].strip(), first[pos + 1:]
    if rest.startswith("**"):                           # **key:** value
        rest = rest[2:]
    rest = rest.strip()
    if key.startswith("**"):
        key = key[2:]
    if key.endswith("**"):
        key = key[:-2]
    key = key.strip()
    if len(key) >= 2 and key[0] == "`" and key[-1] == "`":
        key = key[1:-1].strip()
    return (key, rest) if key else None


def _cells(line):
    s = line.strip()
    cells, cur, i = [], "", 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur += "|"
            i += 2
            continue
        if s[i] == "|":
            cells.append(cur)
            cur = ""
        else:
            cur += s[i]
        i += 1
    cells.append(cur)
    if s.startswith("|"):
        cells = cells[1:]
    if cells and s.endswith("|") and not s.endswith("\\|"):
        cells = cells[:-1]
    return [c.strip() for c in cells]


def _table(lines):
    """The first table in these lines -> [[cell...]...] (row 0 is the header, the separator line is left out); none = None."""
    inside = _fenced(lines)
    for i in range(len(lines) - 1):
        if inside[i] or inside[i + 1] or "|" not in lines[i] or "-" not in lines[i + 1] or not SEP.match(lines[i + 1]):
            continue
        rows, j = [_cells(lines[i])], i + 2
        while j < len(lines) and not inside[j] and lines[j].strip() and "|" in lines[j]:
            rows.append(_cells(lines[j]))
            j += 1
        return rows
    return None


def _json_block(body):
    """When a section's own text is nothing but one ```json block -> (True, value); else (False, None)."""
    a, b = 0, len(body)
    while b > a and not body[b - 1].strip():
        b -= 1
    while a < b and not body[a].strip():
        a += 1
    if b - a < 2:
        return False, None
    m, s = FENCE.match(body[a]), body[b - 1].strip()
    if not m or m.group(2).strip().lower() != "json":
        return False, None
    mark = m.group(1)
    if not (s and s[0] == mark[0] and len(s) >= len(mark) and not s.strip(mark[0])):
        return False, None
    inside = _fenced(body[a:b])
    if not all(inside) or any(FENCE.match(l) and l.strip()[0] == mark[0] and len(FENCE.match(l).group(1)) >= len(mark)
                              and not l.strip().strip(mark[0]) for l in body[a + 1:b - 1]):
        return False, None
    try:
        return True, json.loads("\n".join(body[a + 1:b - 1]))
    except ValueError:
        return False, None
