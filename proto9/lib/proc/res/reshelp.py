# reshelp.py: the rows of a resource kernel's help ("help" in aos-spec/base/call).
from aos_help import HELP_ROW

NAME = ('<name>', 'the resource; one with spaces goes in quotes')
NUMBER = ('<number>', 'its number in queue')
KEY = ('<key>', 'the key take answered with that number')
FROM = ('--from <name>', 'who asks: the root of a proc, or any name')

HELP = [
    ('ls [<name>]', 'the resources here: name, used, max, waiting, unit, open or hold, in words; "-" for none', [NAME]),
    ('queue [<name>]', 'who holds and who waits: number, held or waiting, seconds, resource, amount, from, spent, note', [NAME]),
    ('take <name>[=<amount>] --from <name> [--note <text>] [--nowait] [--again]',
     'wait in line and hold a place until this request closes; answers "place <number> <key>" once it is given', [
         ('<amount>', 'how much of it, 1 when not given'), ('--from <name>', 'who asks; it must be said'),
         ('--note <text>', 'what it is for; queue shows it'), ('--nowait', 'when it would have to wait, answer 1 at once'),
         ('--again', 'it is in use already (this kernel started again): always given')]),
    ('tell <number> <key> [--amount <n>] [--spent <n>] [--note <text>]', 'a holder says how it uses its place', [
        NUMBER, KEY, ('--amount <n>', 'it needs only this much now; the rest goes to the next in line'),
        ('--spent <n>', 'what it used up so far, all together; never less than before'), ('--note <text>', 'what it does now')]),
    ('set <name> [--max <n>|none] [--unit <text>] [--says <text>] [--from <name>]',
     'declare a resource, or change one; what is not given stays', [
         NAME, ('--max <n>', 'how much there is to hold at one time; none (a new one): no end, it is only counted'),
         ('--unit <text>', 'what the numbers count, such as B'), ('--says <text>', 'one line for people: what it is'), FROM]),
    ('rm <name> [--from <name>]', 'take a resource away; not while someone holds it or waits', [NAME, FROM]),
    ('hold <name> [--from <name>]', 'give no more places of it; who holds one keeps it', [NAME, FROM]),
    ('go <name> [--from <name>]', 'give places of it again', [NAME, FROM]),
    ('move-to <number> [<position>] [--from <name>]', 'move one that waits, among those waiting for the same resource', [
        NUMBER, ('<position>', '0 (the default) first, -1 last; out of range: the nearest end'), FROM]),
    ('drop <number> [<reason>...] [--from <name>]', 'send one that waits away: it gets 5 with the reason; a holder is not dropped', [
        NUMBER, ('<reason>', 'one short sentence; the one that waits reads it'), FROM]),
    ('status', 'idle, busy (someone holds or waits) or stopping'),
    HELP_ROW]
