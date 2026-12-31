# late.py ROOT PID WHAT FROM TO: a limit for the proc, set by this process, in which WHAT raises what nobody thought of: at its calls FROM..TO
import os, sys
sys.path[:0] = [os.path.join(os.environ['T_HOME'], 'lib', d) for d in ('base', 'proc/ns', 'proc/kernel')]
import aos_path, kernlimitlate as late
root, pid, what, lo, hi = sys.argv[1:]
real, scope, calls = getattr(late, what, None), late.Late.scope, []


def bad(*a):
    calls.append(1)
    if int(lo) <= len(calls) <= int(hi):
        raise RuntimeError('made to fail')
    return real(*a)


def begun(self, unit):      # before it nothing is moved yet
    if real:
        setattr(late, what, bad)
    scope(self, unit)


late.Late.scope = begun
print(late.bring('team', root, int(pid), False, {'mem': 200 << 20}, f'aos-limit-bug-{os.getpid()}.scope', bad)[0])
