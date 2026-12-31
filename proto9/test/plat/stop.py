#!/usr/bin/env python3
# stop.py: platproc.on_stop on a system with signals: both words each time, a raise comes through, one that comes during another waits (short own processes).
import os, signal, sys, unittest

sys.dont_write_bytecode = True
BASE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base')
sys.path.insert(0, BASE)
import aos_path  # noqa: E402,F401  (every module folder of lib/ on the path)
import plat  # noqa: E402
import platproc  # noqa: E402

# a child's program: the layer, then CODE; it says "up" once it has set what it sets
LAYER = 'import os, signal, sys, threading, time; sys.dont_write_bytecode = True; sys.path.insert(0, %r); import aos_path, platproc\n' % BASE


def needs(cap):
    """The case is only for a machine that has cap (run says NOT HERE else)."""
    def mark(f):
        f.cap = cap
        return f
    return mark


def py(code):
    return platproc.start(platproc.Launch([sys.executable, '-c', code]), None, None, 'pipe', 'pipe')


@needs(plat.SH)      # signals (proc_win.py has the others)
class OnStop(unittest.TestCase):
    def child(self, code):
        p = py(LAYER + code)
        self.addCleanup(p.stderr.close)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait, 10)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline(), b'up\n')
        return p

    def test_both_words_each_time(self):
        p = self.child('platproc.on_stop(lambda why: os.write(1, why.encode() + b"\\n")); print("up", flush=True); time.sleep(30)')
        for sig, word in ((signal.SIGTERM, b'stop\n'), (signal.SIGINT, b'interrupt\n')) * 2:
            p.send_signal(sig)
            self.assertEqual(p.stdout.readline(), word)

    def test_a_raise_comes_through(self):
        p = self.child('def fn(why): raise SystemExit(143)\nplatproc.on_stop(fn); print("up", flush=True); time.sleep(30)')
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(10), 143)

    def test_one_during_another_waits(self):      # two stops in a row locked a kernel: its fn sets an Event
        p = self.child('d = []\ndef fn(why):\n    d.append(1)\n    if why == "stop":\n        os.kill(os.getpid(), 2); time.sleep(0.2)\n'
                       '    os.write(1, b"%s %d\\n" % (why.encode(), len(d))); d.pop()\nplatproc.on_stop(fn); print("up", flush=True); time.sleep(30)')
        p.send_signal(signal.SIGTERM)
        self.assertEqual([p.stdout.readline(), p.stdout.readline()], [b'stop 1\n', b'interrupt 1\n'])

    def test_no_interrupt(self):
        p = self.child('signal.signal(signal.SIGINT, signal.SIG_IGN); platproc.on_stop(lambda why: os.write(1, why.encode() + b"\\n"), interrupt=False)\n'
                       'assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN\nprint("up", flush=True); time.sleep(30)')
        p.send_signal(signal.SIGINT)
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.stdout.readline(), b'stop\n')


if __name__ == '__main__':
    unittest.main()
