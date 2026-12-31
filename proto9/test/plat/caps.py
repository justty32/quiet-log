#!/usr/bin/env python3
# caps.py: the sixteen capabilities, the table of platforms, the backends and the none backend of plat, and platcaps.
import errno, importlib.util, os, subprocess, sys, tempfile, unittest
from unittest import mock

sys.dont_write_bytecode = True
BASE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import plat  # noqa: E402
import platpath  # noqa: E402

NAMES = ('held link-dir link-file fifo caller ask-stop proc-env sh terminal box-files box-net box-procs box-nested '
         'limit-mem limit-cpu screen').split()


def on(system):
    """sys.platform is system, for calls of ours only: the stdlib reads it too."""
    return mock.patch.object(sys, 'platform', system)


class Table(unittest.TestCase):
    def test_names(self):
        self.assertEqual(sorted(plat.NAMES), sorted(NAMES))
        constants = [getattr(plat, n.upper().replace('-', '_')) for n in NAMES]
        self.assertEqual(constants, NAMES)
        for family, meaning in plat.NAMES.values():
            self.assertIn(family, plat.FAMILIES)
            self.assertTrue(meaning)

    def test_rows(self):
        self.assertEqual(len(plat.FAMILIES), 8)
        self.assertLess(set(plat.BASE), set(plat.FAMILIES))
        for row in plat.ROWS.values():
            self.assertEqual(sorted(row), sorted(plat.FAMILIES))

    def test_unknown_names(self):
        for call in (lambda: plat.why_not('nonsense'), lambda: plat.lacks('a', 'box', 'b'),
                     lambda: plat.backend('nonsense'), lambda: plat.part('posix', 'box')):
            self.assertRaises(ValueError, call)


class NoRow(unittest.TestCase):
    def test_paths_and_first_call(self):
        with on('darwin'):
            self.assertTrue(platpath.is_abs('/a'))
            none = plat.backend('file')
            with self.assertRaises(OSError) as c:
                none.make_link('a', 'b')
        e = c.exception
        self.assertIsInstance(e, plat.NotHere)
        self.assertEqual((e.errno, e.cap, e.why), (errno.ENOSYS, 'file', 'nothing in aos gives it on darwin'))
        self.assertEqual(str(e), 'this machine cannot do it: it has no file: nothing in aos gives it on darwin')
        self.assertEqual(e.strerror, str(e))

    def test_none_backend(self):
        with on('darwin'):
            hold, box = plat.backend('hold'), plat.backend('box')
        self.assertEqual((hold.cap, box.cap), ('held', 'box'))
        self.assertEqual(box.why_not({}, 'x'), 'nothing in aos gives it on darwin')
        self.assertFalse(hasattr(box, '__wrapped__'))
        with self.assertRaises(plat.NotHere) as c:
            hold.hold('/')
        self.assertIn('it has no held (a folder held so that', str(c.exception))

    def test_caps_and_back(self):
        before = plat.caps()
        for system, seen in (('darwin', 'darwin'), ('win32', None)):
            with on(system):
                said = plat.caps()
            self.assertEqual(sorted(said), sorted(NAMES))
            built = ('file', 'hold', 'proc', 'view', 'chan') if system == 'win32' else ()      # families that have a backend there
            self.assertTrue(all(why for n, why in said.items() if plat.NAMES[n][0] not in built), said)
            if seen:
                self.assertEqual(set(said.values()), {'nothing in aos gives it on ' + seen})
        self.assertEqual(plat.caps(), before)

    def test_lacks(self):
        with on('darwin'):
            said = plat.lacks('eca open', 'screen', 'nothing opened')
        self.assertEqual(said, 'eca open: this machine cannot do it: it has no screen (a terminal that stays and can be read '
                               'and typed into): nothing in aos gives it on darwin; nothing opened')


class Loading(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.mkdir(os.path.join(self.tmp, 'tmpos'))
        row = dict.fromkeys(plat.FAMILIES, 'tmpos')
        for p in (mock.patch.object(plat, 'HERE', self.tmp), mock.patch.dict(plat.ROWS, {'tmpos': row}),
                  mock.patch.dict(plat._loaded), mock.patch.dict(sys.modules)):
            p.start()
            self.addCleanup(p.stop)

    def write(self, name, text):
        with open(os.path.join(self.tmp, 'tmpos', name), 'w', encoding='utf-8') as f:
            f.write(text)

    def test_loaded_once_with_part(self):
        self.write('helper.py', 'RUNS = []\n')
        self.write('b_box.py', "import plat\nhelper = plat.part('tmpos', 'helper')\nhelper.RUNS.append(1)\n"
                               "def caps():\n    return {plat.BOX_FILES: '', plat.BOX_NET: 'no net'}\n")
        with on('tmpos'):
            box = plat.backend('box')
            self.assertIs(plat.backend('box'), box)
            said = plat.caps()
        self.assertEqual(box.__name__, 'plat_tmpos_box')
        self.assertIs(sys.modules['plat_tmpos_helper'], box.helper)
        self.assertEqual(box.helper.RUNS, [1])
        self.assertEqual([said[n] for n in ('box-files', 'box-net', 'box-procs', 'held')],
                         ['', 'no net', 'not built yet', 'not built yet'])

    def test_broken_backend(self):
        self.write('b_screen.py', "raise ImportError('no such library')\n")
        with on('tmpos'):
            self.assertRaises(ImportError, plat.backend, 'screen')
            self.assertEqual(plat.why_not('screen'), 'no such library')
        self.assertNotIn('plat_tmpos_screen', sys.modules)

    def test_missing_part(self):
        self.assertRaises(FileNotFoundError, plat.part, 'tmpos', 'absent')
        self.assertNotIn('plat_tmpos_absent', sys.modules)


class Program(unittest.TestCase):
    def run_it(self, *args):
        program = os.path.join(BASE, 'plat', 'platcaps')
        return subprocess.run([sys.executable, program, *args], capture_output=True, text=True, timeout=20,
                              env={'PATH': '/nonexistent'})

    def test_platcaps(self):
        r = self.run_it()
        self.assertEqual((r.returncode, r.stderr), (0, ''))
        rows = [line.split('\t') for line in r.stdout.splitlines()]
        self.assertEqual(sorted(row[0] for row in rows), sorted(NAMES))
        for row in rows:
            self.assertEqual(len(row), 3, row)
            self.assertIn(row[1:2], (['yes'], ['no']))
            self.assertEqual(row[1] == 'yes', row[2] == '', row)

    def test_usage(self):
        r = self.run_it('x')
        self.assertEqual((r.returncode, r.stdout, r.stderr), (2, '', 'usage: platcaps\n'))


if __name__ == '__main__':
    unittest.main()
