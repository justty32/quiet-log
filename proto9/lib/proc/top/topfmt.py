# topfmt.py: aos-top --live's texts for the screen: sizes, ages, and a text cut to its width with nothing in it a terminal would act on.
import unicodedata

from aos_shown import MORE


def size(n, base=1000):
    if n is None:
        return '-'
    for unit in ('', 'K', 'M', 'G', 'T'):
        if n < base or unit == 'T':
            return f'{n:.0f}{unit}' if n >= 10 or not unit else f'{n:.1f}{unit}'
        n /= base


def load(use):
    """-> the texts of the CPU and memory of a row or its total; '+': some of it was not told, so it is at least this."""
    cpu, mem = ('+' if k in use['short'] else '' for k in ('cpu', 'mem'))
    return '-' if use['cpu'] is None else f"{use['cpu']:.0f}%{cpu}", '-' if use['mem'] is None else size(use['mem'], 1024) + mem


def age(s):
    s = max(0, int(s))
    if s < 600:
        return f'{s}s' if s < 60 else f'{s // 60}m{s % 60:02}'
    if s < 36000:
        return f'{s // 60}m' if s < 3600 else f'{s // 3600}h{s % 3600 // 60:02}'
    return f'{s // 3600}h' if s < 86400 else f'{s // 86400}d'


def fit(text, width, right=False, keep_end=False):
    """text in exactly width cells, with nothing in it that a terminal would act on. Too long: cut, '~' at the end; keep_end: its end
    stays, MORE in front (none where width has no room beside it)."""
    out, n = [], 0
    text = ''.join(c if c.isprintable() else '?' for c in str(text))
    cells = [0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in text]
    cut = sum(cells) > width
    end = cut and keep_end
    front = MORE if end and width > len(MORE) else ''
    back = '~' if cut and not end and width > 0 else ''
    room = width - len(front) - (cut and not end)
    for c, w in reversed(list(zip(text, cells))) if end else zip(text, cells):
        if n + w > room:
            break
        out.append(c)
        n += w
    if end:
        out.reverse()
        while out and unicodedata.combining(out[0]):      # its letter was cut off
            del out[0]
    out = front + ''.join(out) + back
    pad = ' ' * (width - n - len(front) - len(back))
    return pad + out if right else out + pad
