This file is the main block of the resource kernel spec: declaring a resource, asking for a place and holding it, reporting, looking, deciding who goes first, stopping, and exit codes.

# res: main

← [res](readme.md)

proc, state, log, `ctl stop`: see aos-spec/proc. Request, endpoint: see aos-spec/base/req. `help`: see aos-spec/base/call. Below, K is the endpoint of the resource kernel.

## Role

### Where K accepts requests

K is a proc and itself accepts requests (`.sock`). Call it as `K res <word>`; its files are under `K/res/`, and `K/res` accepts the same words without the leading `res` (see "Two spellings of one call" in aos-spec/base/ext). It has none of `exec`, `kill`, `ls`, `procs` of aos-spec/proc/kernel.

### Names and numbers

- A resource name is one line of at most 64 characters, without a tab or `=`, with no space around it, not starting with `-`. Spaces inside are allowed.
- An amount is a whole number from 1 up; a max and a `--spent` may be 0.
- `--from <name>` says who asks: the root of a proc, or any other name. It is self-reported and not checked. `take` requires it; elsewhere it is `-` when absent, and goes to the log.

## Declare

### set, rm

```
res set <name> [--max <n>|none] [--unit <text>] [--says <text>] [--from <name>]
res rm <name> [--from <name>]
```

- `set` declares a resource or changes one; what is not given stays. `--max` is how much can be held at one time; `none`, the default of a new one, means no end: it is only counted. `--unit` is what the numbers count, `--says` one line for people.
- A new max counts at once for those waiting. A max below what is held takes nothing back; nothing is given until enough has come back. One that waits for more than the new max gets 5.
- `rm` takes a resource away; 1 while someone holds it or waits for it.

What is declared is kept in `K/res/kinds.json` across a restart. When K cannot read that file it does not start, and leaves the file as it is.

### hold, go

`res hold <name>` gives no more places of it, and those who come wait; holders keep theirs. `res go <name>` gives them again. A hold is kept across a restart.

## Places

### take

```
res take <name>[=<amount>] --from <name> [--note <text>] [--nowait] [--again]
```

Ask for a place of `<amount>`, 1 when not given.

- When it is given, the first stdout line is `place <number> <key>`, and the request stays open. The open request is the place: it is given back when the connection is gone, whatever the reason. No word gives it back.
- Until then the caller waits in line, with no time limit. A caller whose connection is gone leaves the line.
- `--note`: what it is for, shown in `queue`.
- `--nowait`: when it would have to wait, answer 1 at once.
- `--again`: the thing is in use already, and its place went when K stopped. It is always given at once, also over the max and on hold.
- More than the max: 5 at once.

### Whose turn it is

Each resource has its own line, in the order they came. The first gets its place as soon as its amount is free. While the first does not fit, those behind it wait too, also one that would fit, so a large request is not passed over for ever.

### tell

```
res tell <number> <key> [--amount <n>] [--spent <n>] [--note <text>]
```

A holder says, in a request of its own, how it uses its place; `<number>` and `<key>` are those of its place line. At least one flag is needed.

- `--amount`: it needs only this much now; the rest goes to the next in line. For more, take another place.
- `--spent`: what it has used up so far, all together, in the resource's unit. It never falls.
- `--note`: what it does now.
- A number not held, a wrong key, a larger amount or a smaller spent: 1, nothing changed.

## Decide who goes first

First come, first served is all K knows. Any other order is decided outside, by a person, a small program or a model that reads the line and uses only `move-to`.

- `res move-to <number> [<position>] [--from <name>]` moves one that waits, among those waiting for the same resource: 0, the default, is first, -1 last, out of range the nearest end.
- `res drop <number> [<reason>...] [--from <name>]` sends one that waits away: it gets 5 with the reason.
- Both answer 1 for a number that does not wait: a holder is neither moved nor dropped.

## Look

### ls, queue, status

Lines with fields separated by tabs; `-` is none.

- `res ls [<name>]`: one line per resource: name, used, max, waiting (how many callers), unit, `open` or `hold`, says.
- `res queue [<name>]`: one line per place, holders first, then those waiting in their order: number, `held` or `waiting`, seconds since then, resource, amount, from, spent, note.
- `res status`: `busy` while someone holds or waits, `idle` when nobody does, `stopping` once stopping begins.

### now.json

`K/res/now.json` is the same for programs that read a file: one JSON object, replaced as a whole each time something changes.

| Key | Value |
|---|---|
| `at` | when it was written, seconds since 1970 (UTC) |
| `resources` | one object per resource, by name: `name`, `used`, `max`, `waiting`, `unit`, `hold` (true or false), `says`, `spent` |
| `line` | one object per place, in the order of `queue`: `n` (its number), `state` (`held` or `waiting`), `name`, `amount`, `from`, `since` (seconds since 1970), `spent`, `note` |

A value that is none is null. `spent` of a resource is the total since K started or the resource was declared, also of those that left; null when nobody told any. Keys are never shown. An old `at` only means that nothing changed since. K removes the file when it stops; one that was killed leaves it behind, so a reader checks that K runs.

### Readings

`K readings kernel.use/v1` and `kernel.use/v2` give the same as aos-spec/proc/kernel/costs/use, and the totals are kept in `K/use/res.json` (its page `record.md`). The names `cpu`, `mem` and `proc` are measured by kernels there: a resource so named is left out of the totals of `kernel.use/v2`, so give it another name.

## Stop and start again

On `ctl stop`, everyone who waits or holds, and every new `take`, gets `stopping` and 1. What the holders do goes on; K does not wait for it.

Places are not kept across a restart: the line is empty and numbers start from 1. A holder that still uses the thing asks again with `take --again`, and gets a new number and key.

## What K does not do

- No time limit on a place: one held for ever stays held.
- No limit per asker: one name may hold everything.
- It does not cut off a holder, nor signal it.
- It does not start or watch what the place is for.

## Hold a place while a command runs

A program such as `res-run <K> <name>[=<amount>] --from <name> -- <command...>` takes a place, runs the command, gives the place back when the command ends, and passes on its exit code. The place must not outlast the command, nor be given back while the command still runs, also when that program is killed.

## Exit codes

| Exit code | Meaning |
|---|---|
| 0 | Done |
| 1 | Not now, or nothing to act on: no place now with `--nowait`, `stopping`, `rm` of one in use, a number or key that `tell`, `move-to`, `drop` cannot act on |
| 2 | The call is wrong, or there is no such resource; change it before retrying |
| 5 | Refused: more than the max, or dropped while waiting |

On non-zero, explain in English on stdout. K's own line starts with `res <K's endpoint>: `.
