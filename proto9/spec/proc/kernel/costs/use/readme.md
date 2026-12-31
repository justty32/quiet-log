This spec defines the question a kernel answers about who uses what below it, and the lines of the answer.

# use: kernel use

← [costs](../readme.md)

`kernel.use/v2` is a cost type under aos-spec/cost/type. Below, X is the proc asked.

## The question

`X readings kernel.use/v2 [--what W]... [--by total|child|proc] [-t <seconds>]` replies with one JSON snapshot per line and one line per series, as in aos-spec/cost/type stat.md.

- `--what`: any text, may be repeated. It matches a line whose `what` equals it or has it as first word: `tokens` matches `tokens in`. Not given: everything known.
- There is no closed list of words. A word nobody knows gets `not offered`, exit code 0.
- `--by`: `child` when not given. See "What each --by gives" in [fold.md](fold.md).
- `-t`: seconds from 0 to 60, 1 when not given.

An empty W, a W with a line break, another `--by`, a `-t` outside 0 to 60, bare `readings`, an unknown format or other words exit 2 and name what is offered.

## Fields

A line always has `kernel`, `who` and `what`. The others are there as needed.

| Field | Meaning |
|---|---|
| `kernel` | root of the one that made the line |
| `who` | root the line is about; a caller's or asker's name; `null` for a shared total |
| `what`, `unit` | free text; `what: null` = everything asked for |
| `part` | `own`: `who` itself. `below`: all that is on the list below it. `gone`: spent by procs no longer there (`cpu`: also by ended runs) |
| `used`, `spent`, `max` | in use now; used since the epoch began; the most it may hold, when someone set a limit |
| `lacks` | how many procs in this sum offer it but gave no number, or an incomplete one: the sum is then a lower bound |
| `silent` | how many procs in this sum do not offer it |
| `says` | the answer in words, when there is no number |
| `state` | of a `proc` line: `running`, `stopped`, `sleeping`, `added`. Of a caller's line: `held`, `orphan`, `waiting`, `running`. Else why a number is missing or old |
| `since` | unix seconds: when the state last changed; for the kernel itself, when it started |
| `note` | free text about the line |
| `sum` | `who`, `held` or `same`: see "Adding" in [fold.md](fold.md) |

`spent` never falls within an epoch, never counts twice, and may lag. A reader that wants a rate subtracts two answers. No line holds a pid, an argument, an environment value or message text.

## Contents

| File | What it is |
|---|---|
| [fold.md](fold.md) | Holes, adding and folding, and what each `--by` gives. |
| [ask.md](ask.md) | Lines of each kind of proc, how a kernel asks below, and a proc that cannot answer. |
| [record.md](record.md) | What a proc writes in `use/`, and what is kept of removed procs. |
| [`type.json`](type.json) | Declares the fields. |
| [`samples.json`](samples.json) | Gives operation requests and expected replies and exits. |
