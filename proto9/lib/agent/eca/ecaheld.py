# ecaheld.py: is a process inside the CLI of an eca that holds a slot of the eca kernel K (its parents have that CLI's aos-eca-run), and the refusal of a call from there that would wait.
# "Waiting inside a held slot" in aos-spec/agent/eca/kernel; how it is seen: aos-spec/agent/eca/kernel/impl/run. eca-run starts its CLI
# only once the slot is given and stays its parent until it ends, so a process with one above it is what that slot is held
# for, whatever its env says and however many scripts are between. Whatever cannot be read counts as not held (fail open).
import os

from agentcompact import parent_pid
import platproc
import platview

NAMES = ('eca-run', 'aos-eca-run')
UP = 64                # how many parents are looked at, as compact's "from inside the round"
HEAD = 1 << 14         # bytes of a command line read: eca-run's own flags stand first

WHY = ('{} refused, {}: it would hold your slot of the eca kernel {} while you wait, and this agent needs a slot there too, so each '
       'could keep the other waiting. {} (--force waits all the same)')
LETTER = ('Send a letter and end your round, the reply wakes you: echo "<text>" | aos req "$AOS_AGENT_SELF" agent mail send --to {} '
          '"<title>"')
TIMER = ('Let a timer of yours ask, outside your round: aos req "$AOS_AGENT_SELF" agent timer add --after 1 -t 600 -- "$AOS_HOME/bin/aos" req {} '
         'agent compact')
PAUSE = 'With -t it leaves the request there and answers soon: aos req {} agent ctl pause -t 1'
WATCH = 'What it does now, at once: aos req {} agent status'
OPEN = 'Without --wait it answers at once: aos req {} eca open'
CALLS = {'ask': ('agent ask', 'nothing was sent', LETTER), 'chat': ('agent chat', 'nothing was sent', LETTER),      # what: the call, what it left, what to do instead
         'listen': ('agent listen', 'the answer is not there yet', LETTER),
         'compact': ('agent compact', 'nothing was changed', TIMER), 'open': ('eca open --wait', 'nothing opened', OPEN),
         'pause': ('agent ctl pause', 'no pause was asked for', PAUSE), 'watch': ('eca watch', 'a round is running', WATCH)}
ONCE = 'Start this source as an agent and send that one a letter'      # a one-shot S agent ask: nobody to send it to yet


def kernel_of(pid):
    """The eca kernel named in the command line of pid when it is an aos-eca-run that takes a slot, else ''."""
    try:
        words = [os.fsdecode(w) for w in platview.argv_text(pid, HEAD).split(b'\0')]
    except OSError:
        return ''
    at = next((i for i, w in enumerate(words[:3]) if os.path.basename(w) in NAMES), None)      # behind its python and that one's flag
    if at is None:
        return ''
    own = words[at + 1:]
    own = own[:own.index('--')] if '--' in own else own      # what follows is the CLI's
    return next((v for f, v in zip(own, own[1:]) if f == '--eca-kernel'), '')


def holds(pid, K):
    """Is pid, or one of its parents, the aos-eca-run of a slot of K? (K spelled through a link is the same K.) False for
    a pid that is None, 0 (another pid namespace, no .sock) or gone."""
    want = os.path.realpath(K)
    for _ in range(UP):
        if not pid or pid <= 1:
            return False
        k = kernel_of(pid)
        if k and os.path.realpath(k) == want:
            return True
        pid = parent_pid(pid)
    return False


def refusal(what, root, K):
    """The one line an agent at root (None: a one-shot of its source) answers to what (a key of CALLS) from inside a held slot of K."""
    call, left, instead = CALLS[what]
    return WHY.format(call, left, K, instead.format(platproc.one_line([root])) if root else ONCE)
