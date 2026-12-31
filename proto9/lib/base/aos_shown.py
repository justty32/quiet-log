# aos_shown.py: a name shown in few characters: its end kept with "..." in front, and names of one list told apart; imports nothing of aos.
import collections

MORE = '...'      # stands for what was cut off


def tail(s, n):
    """s, or of a longer one MORE and its end, n characters in all; n <= len(MORE): only its last n characters."""
    if len(s) <= n:
        return s
    return MORE + s[len(s) - n + len(MORE):] if n > len(MORE) else s[len(s) - max(n, 0):]


def apart(names, n):
    """-> {name: shown form} for names printed in one list: tail(name, n), those with equal forms longer until all differ, at most the
    whole name. For showing only, never input: a form depends on the other names of the list."""
    width = dict.fromkeys(names, n)
    while True:
        shown = {name: tail(name, w) for name, w in width.items()}
        count = collections.Counter(shown.values())
        again = [name for name, form in shown.items() if count[form] > 1 and form != name]      # a whole one cannot grow; only one can have that form
        if not again:
            return shown
        for name in again:
            width[name] = max(width[name], 0) + 1
