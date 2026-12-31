"""refpath: turns a path string, as $ref and an index use it, into (file, pointer): left of `#` is always the file system, right of it always inside the JSON.

#/aaa is the key aaa of the root object, #./bbb the key bbb of the object the string is in, #../ccc the key ccc one level above that.
./zzz.json is a file in the folder of the file the string is in, ../xxx.json one folder up, and yyy.json#/kkk the key kkk in yyy.json.
yyy.json#./ and yyy.json#../ are errors (there is no "current object" in another file), and so are #aaa and yyy.json#aaa.
Standard library only; reads no file."""
import os


class RefPathBad(ValueError):
    """Badly written (`#aaa`, `yyy.json#./...`, `#../` above the root ...). The caller gives it its own error code ($ref: DirectiveBad, index: IndexBad)."""


class RefPathUnknown(ValueError):
    """Well written, but the starting point is not known (which file it is in, or where in that file the object is)."""


def spot(text, file=None, here=None, folder=None):
    """Path string -> (path in the file system, tokens or None).

    text   the path string, as written in the JSON.
    file   the JSON file it is written in (what `#...` without a file name means); None = not known.
    here   where in file the object is that holds the string (tokens, still escaped; [] = the root object); None = not known.
    folder where relative file paths start; not given = the folder of file; neither given = ".".

    Tokens: None = the part left of `#` is all there is (a file or a folder, only the disk knows); [] = that whole JSON file; else
    RFC 6901 tokens (literal, still escaped).
    | written | result |
    | `x.json`, `./x.json`, `../x.json`, `sub/`, an absolute path | (folder/x.json, normalised; None) |
    | `#`, `#/` | (file, [])               the whole document |
    | `#/a/b` | (file, [a, b])             from the root of this file; `..` is not special, it is a key |
    | `#.`, `#./`, `#./b` | (file, here or here+[b]) |
    | `#..`, `#../`, `#../c`, `#../../c` | (file, here less one level, +[c]); above the root = RefPathBad |
    | `y.json#`, `y.json#/`, `y.json#/k` | (folder/y.json, [] or [k]) |
    | `y.json#./...`, `y.json#../...`, `#aaa`, `y.json#aaa`, an empty string, not a string | RefPathBad |"""
    if not isinstance(text, str) or not text:
        raise RefPathBad("a path must be a non-empty string")
    if folder is None:
        folder = os.path.dirname(file) if file else "."
    cut = text.find("#")
    left, right = (text, None) if cut < 0 else (text[:cut], text[cut + 1:])
    if left:
        path = os.path.normpath(left if os.path.isabs(left) else os.path.join(folder or ".", left))
    elif file is None:
        raise RefPathUnknown("%s: # without a file name means this file, but which file is not known" % text)
    else:
        path = file
    if right is None:
        return path, None
    if right in ("", "/"):
        return path, []                                     # `#`, `#/` = the whole file
    if right.startswith("/"):
        return path, right[1:].split("/")                   # RFC 6901, from the root
    if right[0] != ".":
        raise RefPathBad("%s: after # write /, ./ or ../ (e.g. #/key, #./key, #../key)" % text)
    if left:
        raise RefPathBad("%s: #./ and #../ count from the object this path is written in, so they cannot follow a file name; write %s#/POINTER" % (text, left))
    segs, up, i = right.split("/"), 0, 0
    while i < len(segs) and segs[i] in (".", ".."):
        up += segs[i] == ".."
        i += 1
    if i == 0:
        raise RefPathBad("%s: after # write /, ./ or ../ (e.g. #/key, #./key, #../key)" % text)
    rest = segs[i:]                                         # after the leading . and .. every step is a literal token (a later .. is a key)
    if rest == [""]:
        rest = []                                           # `#./`, `#../` = that whole object
    if here is None:
        raise RefPathUnknown("%s: #./ and #../ count from the object this path is written in, but where that is is not known" % text)
    if up > len(here):
        raise RefPathBad("%s: goes above the root of %s (%d level%s up from #/%s)" % (text, path, up, "" if up == 1 else "s", "/".join(here)))
    return path, list(here[:len(here) - up]) + rest


def shown(path, toks):
    """(file, tokens) -> the path written in full: None or [] = the file alone (all of it), else file#/a/b."""
    return path if not toks else "%s#/%s" % (path, "/".join(toks))
