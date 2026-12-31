#!/usr/bin/env python3
# bare.py: the program of the plain procs of the fit tree: a proclib proc of domain "bare" with nothing in it; BARE_STATE=1: it writes X/state too.
import os, sys
sys.path.insert(0, os.environ['AOS_HOME'] + '/lib/base')
import aos_path  # noqa: F401
import proclib as P


class Bare(P.Proc):
    DOMAIN = 'bare'

    def up(self):
        if os.environ.get('BARE_STATE'):
            self.set_state('running')

    def dom(self, argv, stdin, out):
        return P.reply(out, 2, 'bare: nothing to ask here')


sys.exit(Bare(os.environ['AOS_PROC_SELF']).run())
