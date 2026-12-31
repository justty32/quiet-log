# stubrun.py: (Windows) runs a stub as sh would: stubrun.py <the stub> <words...>; b_proc.argv_of puts it before a stub that tells its program something.
import os
import sys


def main(file, words):
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), '..'))
    import plat
    b = plat._load(os.path.join(plat.HERE, 'win', 'b_proc.py'), 'plat_win_proc')
    try:
        with open(file, encoding='utf-8', newline='') as f:
            target, kind = b.stub_target(f.read().replace('\r\n', '\n'))
        target = b.at_home(target, file)
        if kind == 'tool':      # only the word tooldef comes here, of a path cmd cannot take
            with open(target + '/tooldef.json', 'rb') as f:
                sys.stdout.buffer.write(f.read())
            return 0
        os.environ.update(AOS_OBJ=os.path.dirname(os.path.realpath(file)), AOS_OP='exec')
        argv = b.argv_of(target, words)
    except (OSError, TypeError) as e:
        sys.stderr.write('%s: cannot be run: %s\n' % (file, e))
        return 126
    sys.path.pop(0)
    if argv[0] == sys.executable and argv[1:2] == [target]:      # a python program without words of its own for python: in this process
        sys.argv[:] = argv[1:]
        sys.path[0] = os.path.dirname(os.path.realpath(target))
        with open(target, 'rb') as f:
            code = compile(f.read(), target, 'exec')
        me = sys.modules['__main__'] = type(sys)('__main__')      # as python starts a file; runpy does the same and takes 16 ms to load
        me.__file__ = target
        exec(code, me.__dict__)
        return 0
    import subprocess
    try:
        return subprocess.run(argv).returncode
    except OSError as e:
        sys.stderr.write('%s: cannot be run: %s\n' % (target, e))
        return 126


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2:]))
