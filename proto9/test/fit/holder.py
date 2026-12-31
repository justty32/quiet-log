#!/usr/bin/env python3
# holder.py: the program of the procs of the fit tree that hold hooks: domain "holder" (fire EVENT [JSON], say TEXT, hook), and the optional word cwd.
import json, os, sys
sys.path[:0] = [os.environ['AOS_HOME'] + d for d in ('/lib/proc', '/lib/proc/hook', '/lib/base')]
import aos_path  # noqa: F401
import proclib as P
from prochook import HookMixin
class Holder(HookMixin, P.Proc):
    DOMAIN = 'holder'
    def __init__(self, root):
        super().__init__(root)
        self.children = set()
        self.hook_setup('holder', ['before_go', 'after_go'], os.path.join(self.dir, 'hooks.json'), 'holder proc')
        self.hooks_load()
    def fail_text(self, msg):
        return f'holder {self.root}: {msg}'
    def handle(self, argv, stdin, out):
        if argv == ['cwd']:
            out.write(os.getcwd() + '\n'); return 0
        if argv[:2] == ['cwd', 'set'] and len(argv) == 3:
            if not argv[2].startswith('/'):
                return P.reply(out, 1, 'cwd set: give an absolute path')
            if not os.path.isdir(argv[2]):
                return P.reply(out, 1, 'cwd set: not a folder: ' + argv[2])
            os.chdir(argv[2]); return 0
        return super().handle(argv, stdin, out)
    def dom(self, argv, stdin, out):
        if argv and argv[0] == 'hook':
            return self.h_hook(argv[1:], out)
        if argv[:1] == ['fire'] and len(argv) in (2, 3):
            r = self.gate(argv[1], json.loads(argv[2]) if len(argv) == 3 else {'event': argv[1]})
            if r:
                return P.reply(out, 1, f'blocked by {r[0]}: {r[1]}')
            return 0
        if argv[:1] == ['say'] and len(argv) == 2:
            print('holder: ' + argv[1], file=sys.stderr, flush=True); return 0
        return P.reply(out, 2, 'holder: fire, say, hook here')
sys.exit(Holder(os.environ['AOS_PROC_SELF']).run())
