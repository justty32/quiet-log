#!/usr/bin/env python3
# path.py: platpath (is_abs, under, is_name, parts, head, elsewhere, is_root, SEPS) follows "The file system and objects" (spec/base/main-detail.md) under both rule sets.
import os, sys, tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base'))
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import plat  # noqa: E402
import platpath  # noqa: E402

# path, absolute on unix, absolute on Windows
TABLE = (
    ('/', True, False),
    ('/a/b', True, False),
    ('//host/share', True, False),
    ('', False, False),
    ('a', False, False),
    ('a/b', False, False),
    ('./a', False, False),
    ('~/a', False, False),
    ('$AOS_HOME/a', False, False),
    ('a://b', False, True),      # by the table: the drive "a" and ":/"
    (' /a', False, False),
    ('C:\\a\\b', False, True),
    ('C:/a', False, True),
    ('z:\\', False, True),
    ('C:', False, False),
    ('C:a', False, False),
    ('1:\\a', False, False),
    ('ab:\\a', False, False),
    ('\\\\host\\share\\a', False, True),
    ('\\a', False, False),
    ('a\\b', False, False),
    ('\u4e2d:\\a', False, False),
)


# p, folder, under on unix, under on Windows
UNDER = (
    ('/a', '/a', True, True),
    ('/a/b', '/a', True, True),
    ('/ab', '/a', False, False),
    ('/a', '/a/b', False, False),
    ('/a', '/', True, True),
    ('/a/b', '/a/', True, True),
    ('', '/', False, False),
    ('a', '/', False, False),
    ('/a\\b', '/a', False, True),
    ('/A/b', '/a', False, True),
    ('C:\\a\\b', 'c:/A', False, True),
    ('C:\\a', 'C:\\', False, True),
)
# s, one name on unix, on Windows
NAMES = (('a', True, True), ('a.b', True, True), ('...', True, False), ('', False, False), ('.', False, False), ('..', False, False),
         ('a/b', False, False), ('/', False, False), ('a\\b', True, False), ('\\', True, False), ('..\\a', True, False),
         ('C:a', True, False), ('ab:c', True, False), ('a.', True, False), ('a ', True, False), (' a', True, True), ('a\n', True, False), ('a*', True, False),
         ('NUL', True, False), ('con', True, False), ('Com1.txt', True, False), ('nul .a', True, False), ('null', True, True), ('com', True, True),
         ('com10', True, True), ('a.nul', True, True), ('.nul', True, True), ("a'b,;=~$%&()[]{}!@#^`+", True, True), ('\u4e2d \u6587', True, True))
# p, its names on unix, on Windows
PARTS = (('', [], []), ('a', ['a'], ['a']), ('/a//b/', ['a', 'b'], ['a', 'b']), ('./a/../b/.', ['a', '..', 'b'], ['a', '..', 'b']),
         ('..\\a', ['..\\a'], ['..', 'a']), ('a/b\\..\\..\\c', ['a', 'b\\..\\..\\c'], ['a', 'b', '..', '..', 'c']))
# p, its names with "." kept on unix, on Windows
DOTS = (('./a/./b/.', ['.', 'a', '.', 'b', '.'], ['.', 'a', '.', 'b', '.']), ('//x', ['x'], ['x']), ('a\\.\\b', ['a\\.\\b'], ['a', '.', 'b']))
# p, what stands before its first name on unix, on Windows
HEADS = (('', '', ''), ('a/b', '', ''), ('/a', '/', '/'), ('//h/s/x', '/', '//h/s/'), ('\\a', '', '\\'), ('C:', '', 'C:'), ('C:a', '', 'C:'),
         ('C:\\a', '', 'C:\\'), ('c:/a', '', 'c:/'), ('\\\\h\\s\\x', '', '\\\\h\\s\\'), ('\\\\h', '', '\\\\h'),
         ('\\\\?\\C:\\a', '', '\\\\?\\C:\\'), ('\\\\.\\pipe\\x', '', '\\\\.\\'), ('\\??\\C:\\a', '', '\\'))
# p, names a host's share or a device under Windows' rules (never on unix)
ELSEWHERE = (('\\\\h\\s\\x', True), ('//h/s/x', True), ('\\/h', True), ('\\\\?\\C:\\x', True), ('\\\\.\\pipe\\x', True),
             ('\\??\\C:\\x', True), ('/??/x', True), ('\\a', False), ('/a', False), ('C:\\a', False), ('a\\\\b', False), ('', False))
# p, nothing above it on unix, on Windows
ROOTS = (('/', True, False), ('//', False, False), ('', False, False), ('/a', False, False), ('C:\\', False, True), ('C:/', False, True),
         ('C:', False, False), ('C:\\a', False, False), ('\\\\host\\share', False, True), ('\\\\host\\share\\a', False, False), (None, False, False))


def main():
    bad = []
    for p, unix, windows in TABLE:
        for rules, want in ((plat.UNIX, unix), (plat.WINDOWS, windows)):
            for q in (p, p.encode('utf-8')):
                got = platpath.is_abs(q, rules)
                if got is not want:
                    bad.append(f'is_abs({q!r}, {rules!r}) is {got!r}, not {want!r}')
        if platpath.is_abs(p) is not platpath.is_abs(p, plat.rules()):
            bad.append(f'is_abs({p!r}) does not answer by the rules of this system')
    for q, want in ((b'/\xff', True), (b'\xff/', False)):      # a name that is not UTF-8
        if platpath.is_abs(q, plat.UNIX) is not want:
            bad.append(f'is_abs({q!r}, {plat.UNIX!r}) is not {want!r}')
    for p, folder, unix, windows in UNDER:
        for rules, want in ((plat.UNIX, unix), (plat.WINDOWS, windows)):
            if platpath.under(p, folder, rules) is not want:
                bad.append(f'under({p!r}, {folder!r}, {rules!r}) is not {want!r}')
    for function, table in ((platpath.is_name, NAMES), (platpath.is_root, ROOTS)):
        for p, unix, windows in table:
            for rules, want in ((plat.UNIX, unix), (plat.WINDOWS, windows)):
                if function(p, rules) is not want:
                    bad.append(f'{function.__name__}({p!r}, {rules!r}) is not {want!r}')
    for p, unix, windows in PARTS:
        for rules, want in ((plat.UNIX, unix), (plat.WINDOWS, windows)):
            if platpath.parts(p, rules) != want:
                bad.append(f'parts({p!r}, {rules!r}) is not {want!r}')
    for function, table, extra in ((platpath.parts, DOTS, {'dots': True}), (platpath.head, HEADS, {})):
        for p, unix, windows in table:
            for rules, want in ((plat.UNIX, unix), (plat.WINDOWS, windows)):
                if function(p, rules, **extra) != want:
                    bad.append(f'{function.__name__}({p!r}, {rules!r}) is {function(p, rules, **extra)!r}, not {want!r}')
    for p, windows in ELSEWHERE:
        for rules, want in ((plat.UNIX, False), (plat.WINDOWS, windows)):
            if platpath.elsewhere(p, rules) is not want:
                bad.append(f'elsewhere({p!r}, {rules!r}) is not {want!r}')
    for name in (row[0] for row in NAMES if platpath.is_name(row[0])):      # and the system takes each as just that name
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, name), 'w').close()
            if os.listdir(d) != [name]:
                bad.append(f'the system makes {os.listdir(d)!r} of {name!r}')
    if platpath.SEPS != ('/' if plat.rules() == plat.UNIX else '/\\'):
        bad.append(f'SEPS is {platpath.SEPS!r}')
    for line in bad:
        print('FAIL', line)
    print(f'path: {len(TABLE)} paths, {len(UNDER)} under, {len(NAMES)} names, {len(ROOTS)} roots, {len(HEADS)} heads, {len(ELSEWHERE)} elsewhere, {len(bad)} fail')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
