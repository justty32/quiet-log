# aos_procstat.py: what /proc says of a process, read as bytes: its name is cut at 15 bytes, so maybe in the middle of a character.
# Read as text such a name raises UnicodeDecodeError, and a live process looks like none. The reading is the layer's (plat/procfs/stat.py).
import os

import plat

_S = plat.part('procfs', 'stat')


def stat(pid):
    """-> the words of /proc/<pid>/stat after the name (0 state, 1 parent, 3 session, 19 start time). OSError: it is gone, or not to be read."""
    return _S.words(pid)


def comm(pid):
    """-> its name, as os.fsdecode has it. OSError as above."""
    return os.fsdecode(_S.name(pid))
