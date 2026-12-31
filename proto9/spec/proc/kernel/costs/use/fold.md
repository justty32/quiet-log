This page defines how the lines of an answer show what is missing, how they add and fold, and what each `--by` gives.

# use: holes, adding and folding

← [use](readme.md)

The question and the fields are in [readme.md](readme.md).

## Three cases kept apart

- **Not offered**: `state: "not offered"` and no number field.
- **Not measured**: the number field is `null`.
- **Zero**: `0`.

## Holes

A proc that gives nothing for an asked word gets a line with `what` = that word (`what: null` when none was given), a `state` and no number field. When no word was given, this is a proc with no reply and no record: what its kernel measures of it is told all the same.

| `state` | When |
|---|---|
| `no answer` | it was not reached, or did not answer in time |
| `bad answer` | it failed, or its reply is over 1 MiB or has a line that is not allowed |
| `not offered` | it does not list the format and has no record, or what it gave has nothing for the word |
| `not asked` | there was not time enough to ask, or no means to |

## Adding

- Lines without `sum` may be added. In each `--by` they add up to the same total.
- A line with `sum` is never added to another. `who`: a keeper's own total. `held`: what held slots use, which is also counted where their processes are. `same`: one thing seen from several places; of those with one `what` and `unit`, the one with the newest `at` wins. They are one thing, so the `what` names the thing in full: two accounts must have two `what`s.

## Folding

In `total` and `child` a kernel makes one line of all lines without `sum` that have one `part`, `what` and `unit`. This is **folding**; it differs from the type's `merge`, where any `null` gives `null`.

- Known numbers are added. A number is `null` only when none is known.
- A line whose `used` or `spent` is `null` counts as `lacks` 1, unless it says `lacks` itself. `lacks` and `silent` add up.
- `says` are joined, each as `<id>: <words>` with the proc's id, up to 500 characters.
- A folded number line has no `state`, `since`, `note` or `max`.
- Holes fold into one line per `part`, word and state, with `silent` (state `not offered`) or `lacks` (the other states) and still no number. So `silent` never stands on a line with a number.
- Lines with `sum` are passed up unfolded; of `same` lines only the newest.
- A folded `spent` that falls, as when a proc is moved out or `below` becomes `gone`, gets a new `epoch`. So does one of whose parts was reset (took a new `epoch`), though the sum may rise. A `used` that falls changes no `epoch`.

`proc` lines are never folded: see "What each --by gives".

## What each --by gives

- `total`: X with all below it, with `who` = X. `own`: X's own. `below`: the `own` and `below` of each of its direct children. `gone`: X's `gone` and theirs. Of the `proc` lines, only X's.
- `child` (default): X's `own` and `gone`, and for each direct child the lines of its `total`, so they cover its whole subtree. The `proc` lines of X and of its direct children.
- `proc`: every proc by itself, at any depth: its `own` and `gone` lines and its `proc` line, not folded.

## Added, stopped and removed procs

- **Added** (`kernel add`): one line `what: null`, `state: "added"` in `child` and `proc`, none in `total`. It is not asked and not summed: its root may be in another sum.
- **Stopped or sleeping**: not asked. It is told from its record, `state` `stopped` or `sleeping`; with no record it is `not offered`.
- **Removed** (`rm --kill`, `rm --mv`): what it and those below it spent moves to `gone` of its kernel: see [record.md](record.md).
