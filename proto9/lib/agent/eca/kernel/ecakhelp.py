# ecakhelp.py: the words of the eca kernel's help -- its rows ("help" in aos-spec/base/call).
from aos_help import HELP_ROW
from ecakcap import ALL, CAP, DEFAULT_MEM, EACH, FILE, GET, MEM_FLAG, NONE, RESET_FLAG, SET, WHO_FLAG
from ecaklimit import HELP_ROWS

FROM_ROW = ('--from <name>', 'who asks: X\'s root (kept in queue, the log and the ledger; a limit\'s "who" matches it)')
NUMBER = ('<number>', 'its number in queue')
HOLD = ('stdin', 'after the slot line: one line "scope <cgroup path>", the scope its CLI runs in, where it is measured')
CAP_ARGS = f'{CAP} {WHO_FLAG} <who> ({MEM_FLAG} <size> | {RESET_FLAG}) [--from <name>]'
CAP_SET = f'{SET} {CAP_ARGS}'

HELP = [
    ('take <cli> [--nowait] [--again] [--how turn|screen] [--from <name>]',
     'hold one slot for a CLI of this kind until the connection closes', [
         ('<cli>', 'the kind of CLI: claude, codex, pi, agy (one lowercase word; a limit\'s "cli" matches it)'),
         ('--nowait', 'when it would have to wait, answer 1 at once instead'),
         ('--again', 'its CLI runs already (the eca kernel started again): always given, even over a limit'),
         ('--how turn|screen', 'a turn off screen (the default) or a screen'), FROM_ROW, HOLD]),
    ('adopt <number> <key> [--how turn|screen]',
     'hold a slot another connection took; that connection then ends (0) without returning it', [
         NUMBER, ('<key>', 'the key take answered with that number'),
         ('--how turn|screen', 'the slot becomes one of that how, judged on the limits as such; over one: 1, nothing changed'),
         HOLD]),
    ('queue', 'list the slots held and the callers waiting: number, state (held, orphan, waiting), seconds, cli, how, '
              'from, memory bytes, cpu seconds; the first line the totals'),
    ('status', 'the eca kernel\'s own status: idle, busy, stopping'),
    ('readings <format>', 'typed snapshots (aos-spec/cost/type stat.md): eca.load/v1, one line for this eca kernel; '
                          'eca.scope/v1, one line for each cgroup of a slot held', [('<format>', 'eca.load/v1 or eca.scope/v1')]),
    ('limit', 'the limit table (limits.json): ls, set'),
    (f'{GET} <variable>', f'read a variable: {CAP}'),
    (f'{SET} <variable> [--flags...]', f'write a variable: {CAP}'),
    ('move-to <number> [<position>] [--from <name>]', 'move a waiting caller to that place among the waiting', [
        NUMBER, ('<position>', '0 (the default) first, 1 second, ...; -1 last, -2 the one before; out of range: the '
                               'nearest end'), FROM_ROW]),
    ('drop <number> [<reason>...] [--from <name>]', 'drop one waiting caller: it gets 5 with the reason (a held slot is '
                                                    'not dropped: it is returned when its CLI ends)', [
        NUMBER, ('<reason>', 'one short sentence; its caller reads it'), FROM_ROW]),
    HELP_ROW]
LIMIT_HELP = [HELP_ROWS[0], (HELP_ROWS[1][0] + ' [--from <name>]', HELP_ROWS[1][1], [FROM_ROW]), HELP_ROW]
GET_HELP = [(CAP, f'the memory caps in force, of each CLI and of all together ({FILE}), listed'), HELP_ROW]
SET_HELP = [(CAP_ARGS, f'set the memory cap of each CLI, of all together or of one agent ({FILE})', [
    (f'{WHO_FLAG} <who>', f'{EACH} (every CLI), {ALL} (all CLIs together), or one agent\'s root'),
    (f'{MEM_FLAG} <size>', 'a size such as 16G or 500M, or a number of bytes'), (f'{MEM_FLAG} {NONE}', 'no cap'),
    (RESET_FLAG, f'back to the default ({EACH} {DEFAULT_MEM}, {ALL} {NONE}); an agent back to {EACH}'),
    ('when it counts', f'{EACH} and an agent: from the next CLI started; {ALL}: at once, and set below what is used now '
                       'the biggest programs are killed'), FROM_ROW]), HELP_ROW]
# the levels help walks down from "eca-kernel"
LEVELS = {('eca-kernel',): HELP, ('eca-kernel', 'limit'): LIMIT_HELP,
          ('eca-kernel', GET): GET_HELP, ('eca-kernel', SET): SET_HELP}
USAGE = ('usage: eca-kernel take <cli> [--nowait] [--again] [--how turn|screen] [--from <name>] | adopt <number> <key> [--how turn|screen] | '
         'queue | status | limit ls | limit set <number> <max> [--from <name>] | '
         f'{GET} {CAP} | {CAP_SET} | move-to <number> [<position>] '
         '[--from <name>] | drop <number> [<reason>...] [--from <name>] | readings <format> | help')
