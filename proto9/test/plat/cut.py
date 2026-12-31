#!/usr/bin/env python3
# cut.py: every place that cuts a path into names answers as the expression before it did (unix), and the tools refuse under Windows' rules.
import importlib.machinery, importlib.util, itertools, json, ntpath, os, subprocess, sys, tempfile, types, unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..'))
BASE = os.path.join(ROOT, 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import plat  # noqa: E402
import platpath  # noqa: E402
import aos_box  # noqa: E402
import aos_real  # noqa: E402

sys.path.insert(1, os.path.join(ROOT, 'tool', 'lib'))
if plat.rules() == plat.UNIX:      # it needs os.O_DIRECTORY
    from aos_tool import writefile  # noqa: E402

unix_only = unittest.skipUnless(plat.rules() == plat.UNIX, 'it compares the unix cuts and tries the tools as they are there')

BITS = ('a', 'b', '..', '.', '', 'C:', 'a\\b')
PATHS = tuple(sorted({pre + '/'.join(t) + post for k in range(1, 6) for t in itertools.product(BITS, repeat=k)
                      for pre in ('', '/', '//') for post in ('', '/')} | {'', '/', '//', '.', '..'}))


def load_link():
    loader = importlib.machinery.SourceFileLoader('aos_link_under_test', os.path.join(ROOT, 'lib', 'proc', 'kernel', 'aos-link'))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


# ---------------------------------------------------------------- the bodies as they were, copied
def old_pick(rs, path):
    done, todo = [], [c for c in path.split("/") if c not in ("", ".")]
    best = None
    names = {}
    for n, real in rs:
        names.setdefault(n, real)
        names.setdefault(real, real)
    if "/" in names:
        best = (names["/"], list(todo))
    while todo and todo[0] != "..":
        done.append(todo.pop(0))
        real = names.get("/" + "/".join(done))
        if real:
            best = (real, list(todo))
    return best


def old_walk(p):
    done = '/' if platpath.is_abs(p) else os.getcwd()
    todo = [(n, False) for n in p.split('/')]
    locked, hops = set(), 0
    while todo:
        n, linked = todo.pop(0)
        if n in ('', '.'):
            continue
        if n == '..':
            if linked:
                locked.update(aos_box._boxes(done))
            done = os.path.dirname(done)
            continue
        q = os.path.join(done, n)
        try:
            to = aos_box.platfile.read_link(q)
        except OSError:
            to = None
        if to is None:
            done = q
            continue
        hops += 1
        if hops > aos_box.HOPS:
            raise OSError('too many links')
        locked.update(aos_box._boxes(done))
        done = '/' if platpath.is_abs(to) else done
        todo[:0] = [(m, True) for m in to.split('/')]
    return done, locked | set(aos_box._boxes(done))


def old_stand_in(p):
    parts = [x for x in p.split('/') if x]
    found = []
    for i in range(len(parts) + 1):
        if parts[i - 1:i] == [aos_real.REAL]:
            continue
        q = '/' + '/'.join(parts[:i])
        try:
            if os.path.islink(os.path.join(q, aos_real.REAL)):
                found.append((q, parts[i:]))
        except ValueError:
            break
    for q, rest in reversed(found):
        if not aos_box.walk(q)[1]:
            return q, rest
    return None


def old_inside(x, place):
    if os.path.isabs(place):
        parts, real = os.path.normpath(place).split('/'), os.path.realpath(x)
        for n in range(1, len(parts) + 1):
            head = '/'.join(parts[:n]) or '/'
            if os.path.realpath(head) == real:
                return os.path.relpath(os.path.normpath(place), head)
    return os.path.relpath(os.path.join(x, place), x)


@unix_only
class Lists(unittest.TestCase):
    """Old expression beside new, the same paths through both."""

    def same(self, name, old, new, paths=PATHS):
        for p in paths:
            a, b = old(p), new(p)
            if a != b:
                self.fail('%s(%r): before %r, now %r' % (name, p, a, b))

    def test_lists(self):
        split = lambda p: p.split('/')
        head = platpath.head
        self.same('writefile.pick', lambda p: [c for c in split(p) if c not in ('', '.')], lambda p: platpath.parts(p[len(head(p)):]))
        self.same('writefile link text, start; kernfd', lambda p: [c for c in split(p) if c], lambda p: platpath.parts(p, dots=True))
        self.same('writefile isabs', os.path.isabs, lambda p: bool(head(p)))
        self.same('writefile link is_abs', platpath.is_abs, lambda p: bool(head(p)))
        self.same('writefile trailing', lambda p: p.endswith('/'), lambda p: p.endswith(tuple(platpath.SEPS)))
        self.same('mailput, nslist, aos_mt', lambda p: '..' in split(p), lambda p: '..' in platpath.parts(p))
        self.same('kernnsneed', lambda p: [c for c in split(p) if c not in ('', '.')][::-1], lambda p: platpath.parts(p)[::-1])
        self.same('kernnsplace.pin_ways', lambda p: split(os.path.realpath(p))[1:-1], lambda p: platpath.parts(os.path.realpath(p))[:-1],
                  [p for p in PATHS if p.startswith('/')][::7] + ['/', '//', '//a'])
        absolute = [p for p in PATHS if p.startswith('/')]
        used = lambda got: ([c for c in got if c not in ('', '.')], os.path.normpath(os.path.join('/s', *got)))
        self.same('kernnsplace.inside_name q', lambda p: used(split(p)[1:]), lambda p: used(platpath.parts(p)), absolute)
        self.same('kernnsplace.inside_name link', lambda p: used(split(p)), lambda p: used(platpath.parts(p)), [p for p in PATHS if p])
        self.same('aos_box.walk', lambda p: [c for c in split(p) if c not in ('', '.')], lambda p: platpath.parts(p[len(head(p)):]))
        self.same('aos_real._stand_in', lambda p: ('/', [c for c in split(p) if c]), lambda p: (head(p) or '/', platpath.parts(p[len(head(p)):], dots=True)))

    def test_bytes(self):
        for p in PATHS[::5]:
            for v in (p.encode(), p.encode() + b'\xff/..', b'\xff' + p.encode()):
                self.assertIs('..' in platpath.parts(os.fsdecode(v)), b'..' in v.split(b'/'), v)

    def test_rel(self):
        rels = sorted({os.path.relpath(p, '/a') for p in PATHS if p} | {'kernel/procs', 'kernel/procs/x', 'kernel/procsx', 'kernel', '..a'})
        self.same('aos-link.do refusal', lambda r: r in ('.', '..') or r.startswith('../') or f'{r}/'.startswith('kernel/procs/'),
                  lambda r: r == '.' or platpath.under(r, '..') or platpath.under(r, 'kernel/procs'), rels)
        self.same('aos-link.do names', lambda r: r.split('/'), platpath.parts, [r for r in rels if r != '.'])
        self.same('kernnscwd', lambda r: r.split('/')[0], lambda r: platpath.parts(r, dots=True)[0], rels)

    def test_spec_names(self):
        for p in PATHS:
            self.assertIs(not all(platpath.is_name(w) for w in p.split('/')), any(w in ('', '.', '..') for w in p.split('/')), p)

    def test_no_new_refusal(self):
        """What mailput, nslist and writefile.walk newly refuse is never reached under unix rules."""
        for p in PATHS:
            self.assertFalse(platpath.elsewhere(p), p)
            names = platpath.parts(p[len(platpath.head(p)):])
            self.assertTrue(all(platpath.is_name(n) for n in names if n != '..'), p)

    def test_kernfd_lists(self):
        for p, want in (('/a/b/.', ['a', 'b', '.']), ('/a/./b', ['a', '.', 'b']), ('/a/b/', ['a', 'b']), ('//x', ['x']), ('/a/../b', ['a', '..', 'b'])):
            self.assertEqual([x for x in p.split('/') if x], want, p)
            self.assertEqual(platpath.parts(p, dots=True), want, p)


@unix_only
class Whole(unittest.TestCase):
    """The whole function before and now, on a small tree of files and links."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = os.path.realpath(d.name)
        os.makedirs(self.d + '/a/b')
        open(self.d + '/a/f', 'w').close()
        os.symlink(self.d + '/a', self.d + '/abs')
        os.symlink('a/b/../.', self.d + '/rel')
        os.symlink('//' + self.d.lstrip('/') + '/a/', self.d + '/two')
        os.symlink(self.d + '/a', self.d + '/a/b/' + aos_real.REAL)
        old = os.getcwd()
        self.addCleanup(os.chdir, old)
        os.chdir(self.d)
        bits = ('a', 'b', 'f', 'abs', 'rel', 'two', '..', '.', '')
        tails = ['/'.join(t) for k in range(1, 4) for t in itertools.product(bits, repeat=k)]
        self.paths = [pre + t + post for t in tails for pre in ('', self.d + '/', '/' + self.d + '/') for post in ('', '/')] + ['/', '//', '']

    def same(self, name, old, new, paths):
        def answer(f, p):
            try:
                return f(p)
            except Exception as e:
                return type(e).__name__
        for p in paths:
            a, b = answer(old, p), answer(new, p)
            if a != b:
                self.fail('%s(%r): before %r, now %r' % (name, p, a, b))

    def test_box_walk(self):
        self.same('aos_box.walk', old_walk, aos_box.walk, self.paths)

    def test_stand_in(self):
        self.same('aos_real._stand_in', old_stand_in, aos_real._stand_in, [os.path.normpath(p) for p in self.paths if p])
        self.assertTrue(any(aos_real._stand_in(os.path.normpath(p)) for p in self.paths if p.startswith(self.d)))

    def test_link_inside(self):
        link = load_link()
        for x in (self.d, self.d + '/a', self.d + '/abs', '/'):
            self.same('aos-link.inside %s' % x, lambda p: old_inside(x, p), lambda p: link.inside(x, p), self.paths[::3] + ['/', '//'])

    def test_pick(self):
        for rs in ([('/a', '/a')], [('/a', '/a'), ('/', '/')], [('/a', '/a'), ('//b', '/c'), ('/a/b', '/b/a')], [('/a', '/a'), ('//', '/')]):
            self.same('writefile.pick %r' % (rs,), lambda p: old_pick(rs, p), lambda p: writefile.pick(rs, p), [p for p in PATHS if p.startswith('/')])

    @unittest.skipUnless(os.open in os.supports_dir_fd, 'no dir_fd')
    def test_open_path_file_dot(self):
        import kernfd
        fd = kernfd.open_path(self.d + '/a/f/', self.d + '/none', last_dir=False)
        os.close(fd)
        with self.assertRaises(NotADirectoryError):
            os.close(kernfd.open_path(self.d + '/a/f/.', self.d + '/none', last_dir=False))


# ---------------------------------------------------------------- Windows' rules, in a child that says so before platpath is loaded
CHILD = '''import os, runpy, sys
sys.dont_write_bytecode = True
root, what = sys.argv[1], sys.argv[2]
sys.path.append(os.path.join(root, 'lib', 'base', 'plat'))
import plat
plat.rules = lambda: plat.WINDOWS
if what == 'pick':
    sys.path.insert(0, os.path.join(root, 'tool', 'lib'))
    from aos_tool import writefile
    import json
    print(json.dumps([writefile.pick([(n, 'R')], p) for n, p in json.load(sys.stdin)]))
elif what == 'tool':
    tool, sys.argv = sys.argv[3], [sys.argv[3]] + sys.argv[4:]
    runpy.run_path(tool, run_name='__main__')
else:
    import json
    sys.path.insert(0, os.path.join(root, 'lib', 'base'))
    import aos_path, mailput, nslist
    print(json.dumps([[mailput.root_why(p)[1], nslist._path_why(p)] for p in json.load(sys.stdin)]))
'''
HERE = plat.rules() == plat.WINDOWS
NO_DIR_FD = 'write_file, mailput and nslist cannot be loaded on Windows yet (O_PATH, pwd)'
SIX = ('read_file', 'list_dir', 'write_file', 'json_get', 'json_ls', 'index_view')
AWAY = ('\\\\h\\s\\x', '//h/s/x', '\\\\?\\C:\\x', '\\\\.\\pipe\\x', '\\??\\C:\\x')
SENTENCE = 'names a share of another host or a device, and this tool does not go there; give a path under the cwd or on a drive of this machine'


def child(cwd, stdin, *args, env=()):
    e = {k: v for k, v in os.environ.items() if not k.startswith('AOS_')}
    e.update(env)
    r = subprocess.run([sys.executable, '-B', '-c', CHILD, ROOT, *args], cwd=cwd, input=stdin.encode(), capture_output=True, env=e, timeout=60)
    return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')


class WindowsRules(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.top = os.path.realpath(d.name)
        self.n = 0

    def folder(self):
        self.n += 1
        cwd = '%s/%d/cwd' % (self.top, self.n)
        os.makedirs(cwd + '/sub')
        with open(cwd + '/old.txt', 'w', newline='\n') as f:
            f.write('old\n')
        return cwd

    def tool(self, name, args, cwd, *more, env=()):
        exe = os.path.join(ROOT, 'tool', 'base', name, '.exec')
        code, out, err = child(cwd, json.dumps(args), 'tool', exe, *more, env=env)
        self.assertEqual(err, '', (name, args))
        return out

    def write(self, path, **kw):
        cwd = self.folder()
        out = self.tool('write_file', {'path': path.replace('<c>', cwd), 'content': 'z'}, cwd, **kw)
        above = sorted(os.listdir(cwd + '/..'))
        self.assertEqual(above, ['cwd'], (path, out))
        files = sorted(os.path.relpath(os.path.join(d, f), cwd) for d, _, fs in os.walk(cwd) for f in fs)
        return out, files

    @unittest.skipIf(HERE, NO_DIR_FD)
    def test_write_file(self):
        for path, made in (('new.txt', 'new.txt'), ('sub/new.txt', 'sub/new.txt'), ('sub\\new.txt', 'sub/new.txt'), ('sub\\..\\x', 'x'),
                           ('<c>\\x', 'x'), ('<c>/x', 'x')):
            out, files = self.write(path)
            self.assertTrue(out.startswith('wrote '), (path, out))
            self.assertEqual(files, sorted(['old.txt', made]), (path, out))
        for code, paths in (('OutsideCwd', ('../x', '..\\x', 'sub\\..\\..\\x', 'sub/..\\..\\x', '<c>\\..\\x', 'C:\\other\\x', '\\x', '/x', 'C:x')),
                            ('PathBad', ('\\\\host\\share\\x', '\\\\?\\<c>\\x', 'x.', 'x ', 'sub./x', 'NUL', 'con', 'NUL.txt', 'COM1', 'old.txt:s', 'ab:c', 'x*')),
                            ('IsFolder', ('sub\\', 'sub\\.', '.')), ('NotAFolder', ('old.txt/.', 'old.txt\\.'))):
            for path in paths:
                out, files = self.write(path)
                self.assertIn('write_file: error: %s ' % code, out, (path, out))
                self.assertEqual(files, ['old.txt'], (path, out))

    def test_shared_sentence(self):
        cwd = self.folder()
        for name in SIX if not HERE else [n for n in SIX if n != 'write_file']:
            for path in AWAY:
                args = dict({'path': path}, **({'content': 'z'} if name == 'write_file' else {}))
                self.assertEqual(self.tool(name, args, cwd), '%s: error: PathBad %s %s\n' % (name, path, SENTENCE))
        self.assertIn(SENTENCE, self.tool('index_view', {'path': '.', 'index': '\\\\h\\s\\i'}, cwd))

    def test_given_folder(self):
        cwd = self.folder()
        self.assertNotIn(SENTENCE, self.tool('read_file', {'path': '\\\\h\\s\\x'}, cwd, '\\\\h\\s'))
        self.assertIn(SENTENCE, self.tool('read_file', {'path': '\\\\h\\s\\..\\t\\x'}, cwd, '\\\\h\\s'))

    @unittest.skipIf(HERE, NO_DIR_FD)
    def test_pick_share_root(self):
        cases = (('\\\\h\\s', '\\\\h\\s\\x'), ('C:\\', 'C:x'))
        self.assertEqual(child(self.folder(), json.dumps(cases), 'pick'), (0, '[["R", ["x"]], null]\n', ''))

    def test_variable(self):
        cwd = self.folder()
        out = self.tool('read_file', {'path': '$AOS_AGENT_SELF\\old.txt'}, cwd, env={'AOS_AGENT_SELF': cwd})
        self.assertIn('old\n' if HERE else 'FileMissing %s\\old.txt:' % cwd, out)      # filled in; Linux takes the "\\" for a letter of the name

    @unittest.skipIf(HERE, NO_DIR_FD)
    def test_roots(self):
        taken = ('C:\\a\\b', 'C:\\A\\b')
        dotdot = ('C:/a/../a/b', 'C:\\a\\..\\a\\b')
        other = ('C:\\a\\b.', 'C:\\a\\b ', 'C:\\a\\NUL', 'C:\\a\\b:s', '\\\\host\\share\\x', '\\\\?\\C:\\a\\b', 'C:b', '\\a\\b')
        cwd = self.folder()
        code, out, err = child(cwd, json.dumps(taken + dotdot + other), 'roots')
        self.assertEqual((code, err), (0, ''))
        got = dict(zip(taken + dotdot + other, json.loads(out)))
        for p in taken:
            self.assertEqual(got[p], [None, ''], p)
        for p in dotdot:
            self.assertIn('".." part', got[p][0], p)
            self.assertIn('".."', got[p][1], p)
        for p in other:
            self.assertTrue(got[p][0] and got[p][0].endswith('; not sent') and got[p][1], (p, got[p]))


@unix_only
class Drives(unittest.TestCase):
    """The walks under Windows' rules, with ntpath and stand-ins for what they ask of the system."""

    def patch(self, target, name, value):
        p = mock.patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        self.links = {}
        self.patch(plat, 'rules', lambda: plat.WINDOWS)
        self.patch(aos_box.platfile, 'read_link', self.links.get)
        self.patch(aos_box, '_boxes', lambda p: [])
        path = types.SimpleNamespace(**{k: getattr(ntpath, k) for k in ('join', 'dirname', 'abspath')}, islink=lambda p: p in self.links)
        self.os = types.SimpleNamespace(path=path, getcwd=lambda: 'C:\\w\\c')

    def test_box_walk(self):
        self.patch(aos_box, 'os', self.os)
        for p, want in (('C:x', 'C:\\w\\c\\x'), ('C:..\\x', 'C:\\w\\x'), ('\\x', 'C:\\x'), ('C:\\a\\b', 'C:\\a\\b')):
            self.assertEqual(aos_box.walk(p)[0], want, p)
        self.links['C:\\w\\c\\l'] = '\\t'
        self.assertEqual(aos_box.walk('l')[0], 'C:\\t')

    def test_link_chain(self):
        import kernnsneed
        self.patch(kernnsneed, 'os', self.os)
        for p, want in (('C:x', 'C:\\w\\c\\x'), ('C:..\\x', 'C:\\w\\x'), ('\\x', 'C:\\x'), ('C:\\a\\b', 'C:\\a\\b')):
            self.assertEqual(kernnsneed.link_chain(p), ([], want), p)
        self.links['C:\\w\\c\\l'] = '\\t'
        self.assertEqual(kernnsneed.link_chain('l\\k'), ([('C:\\w\\c\\l', '\\t')], 'C:\\t\\k'))


@unittest.skipUnless(HERE, 'it asks Windows itself')
class OnWindows(unittest.TestCase):
    """The heads as Windows takes them, and the walk with its own folders and drives."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(os.chdir, os.getcwd())      # first back, then the folder goes
        self.top = os.path.realpath(d.name)
        os.makedirs(self.top + '\\w\\c')
        os.makedirs(self.top + '\\t')
        with open(self.top + '\\f', 'w') as f:
            f.write('x')

    def test_what_elsewhere_names_is_opened(self):
        whole = self.top + '\\f'
        for head in ('\\\\?\\', '\\\\.\\', '\\??\\', '//?/', '//./', '\\/?\\'):
            with open(head + whole) as f:
                self.assertEqual(f.read(), 'x', head)
            self.assertTrue(platpath.elsewhere(head + whole), head)
        self.assertFalse(platpath.elsewhere(whole))

    def test_walk(self):
        drive, c = self.top[:2], self.top + '\\w\\c'
        os.chdir(c)
        aos_box.platfile.make_link(self.top + '\\t', c + '\\l')
        for p, want in ((drive + 'x', c + '\\x'), (drive + '..\\x', self.top + '\\w\\x'), ('\\x', drive + '\\x'), ('l\\x', self.top + '\\t\\x'),
                        ('L/../x', self.top + '\\x')):
            self.assertEqual(os.path.normcase(aos_box.walk(p)[0]), os.path.normcase(want), p)

    def test_walk_from_another_drive(self):
        drive, c = self.top[:2], self.top + '\\w\\c'
        others = [d + ':' for d in 'CDEFGHIJKLMNOPQRSTUVWXYZ' if d != drive[0].upper() and os.path.isdir(d + ':\\')]
        if not others:
            self.skipTest('there is one drive only')
        os.chdir(c)
        os.chdir(others[0] + '\\')
        for p, want in ((drive + 'x', c + '\\x'), (drive + '..\\x', self.top + '\\w\\x'), ('\\x', others[0] + '\\x')):
            self.assertEqual(os.path.normcase(aos_box.walk(p)[0]), os.path.normcase(want), p)


if __name__ == '__main__':
    unittest.main()
