# ecaklimit.py: the eca kernel's limit table K/eca-kernel/limits.json -- reading and checking it, limit ls, limit set.
# "limits.json", "A broken table lets nothing through", "limit" in aos-spec/impl/std/limit; the readings and the two
# keys more ("cli", "how") in "eca-kernel limit" and "Readings of the eca kernel" in aos-spec/agent/eca/kernel/impl. Judging one caller on it is ecakjudge.
# A row of cost "mem" with "then": "kill" is of before the memory caps moved to K/eca-kernel/caps.json (ecakcap): it is not in force
# and breaks nothing; it is only told, with the `set cap` call that says the same (moved).
import json, os

from aos_limit import NAME, Broken, LimitTable, fmt, keys_why, num      # the table itself: aos-spec/impl/std/limit
from ecakbase import CLI_RE, HOWS
from ecakcap import NONE, command

THEN = {'running': ('wait', 'refuse', 'warn'), 'mem': ('wait', 'warn'), 'cpu': ('wait', 'warn')}   # all held readings
OLD = 'kill'                   # the "then" of the old memory rows
MORE = ('cli', 'how')          # ours: count only that kind of CLI, only turns or only screens
HELP_ROWS = [('ls', 'list the limits: number TAB the limit as one JSON line'),
             ('set <number> <max>', 'change one limit\'s "max" in limits.json; counts from the next judged caller')]


def is_old(row):
    return isinstance(row, dict) and row.get('cost') == 'mem' and row.get('then') == OLD


def moved(row, K='K'):
    """What is said of an old row (is_old): one line with the command that sets the same cap."""
    who, mx = row.get('who'), row.get('max', '')
    who = who if isinstance(who, str) and who and who.isprintable() else None      # None: <who>, <size>
    mx = NONE if mx is None else str(mx) if str(mx) and str(mx).isprintable() else None
    every = ' (a cap counts every kind of CLI)' if any(k in row for k in MORE) else ''
    return (f'a memory cap is no limit of this table any more, so this row is not in force: give it with "{command(K, who, mx)}"{every}, '
            f'then take the row out of {NAME}')


def row_why(row):
    """'' when one row is well formed, else why not (English)."""
    if is_old(row):
        return moved(row)
    if why := keys_why(row, MORE):
        return why
    if not isinstance(row['cost'], str) or row['cost'] not in THEN:
        return f'"cost" {json.dumps(row["cost"])} is not a reading measured here ({", ".join(THEN)})'
    if not isinstance(row['who'], str) or not row['who']:
        return '"who" must be "all", "each" or one name (as given with --from)'
    if row['cost'] != 'running' and row['who'] != 'all':
        return f'"who" of {row["cost"]} must be "all" (it is measured for all slots together)'
    if row['per'] != 'now':
        return f'"per" {json.dumps(row["per"])} does not fit {row["cost"]} (a held reading takes now)'
    if not num(row['max']) or row['max'] < 0:
        return '"max" must be a number, 0 or more'
    if row['cost'] == 'running' and row['max'] < 1:
        return '"max" of running must be at least 1'
    if row['then'] not in THEN[row['cost']]:
        return f'"then" {json.dumps(row["then"])} does not fit {row["cost"]} (it takes {" or ".join(THEN[row["cost"]])})'
    if 'cli' in row and not (isinstance(row['cli'], str) and CLI_RE.match(row['cli'])):
        return '"cli" must be one kind of CLI, a lowercase word (claude, codex, pi, agy)'
    if 'how' in row and row['how'] not in HOWS:
        return '"how" must be "turn" or "screen"'
    return ''


class Limits(LimitTable):
    """The limit table of K/eca-kernel (folder): read again at every judging, so a change counts from the next one."""
    NO_LIMIT = 'there is no limit {i} as a JSON object (the table has {n})'

    READS_MAX = True      # so own_max sees an old row also when <max> is no number (16G, null)

    def row_why(self, row):
        return '' if is_old(row) else row_why(row)      # an old row breaks nothing: the others are judged on

    def own_max(self, row, value):
        return (None, value, moved(row, os.path.dirname(os.path.dirname(self.path)))) if is_old(row) else None      # path: K/eca-kernel/limits.json
