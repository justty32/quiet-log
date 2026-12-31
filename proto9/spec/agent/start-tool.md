This file specifies the tool `start`: an agent starts helper agents of its own, gives each one job by letter, and is told when a helper is idle without a report.

# agent: the tool start

← [agent](readme.md)

`start` is one tool in the install, `$AOS_HOME/tool/base/start`, not an extension or a command. X has the ability when X has the tool; its settings are the words the tool was added with (`X agent tools get start` prints them as `"argv"`). It uses `X kernel`, `X agent mail`, a hook on `new_mail` and a timer, as `aos req` calls.

A helper is X's own proc, `X/kernel/procs/<name>`. Below, H is a helper.

## Settings

```
.exec [--src NAME=/abs/folder]... [--max N] [--idle D]
```

- `--src`: a source folder a new helper may be started from, under NAME. With none, no new helper can be started.
- `--max`: how many helpers X may have at once, default 4. Procs that were under X before (see "give") do not count.
- `--idle`: how long a helper may be idle without a report before X is told, default `15m`. D as in `timer add`.

## Setting up

`.exec setup X [settings]` adds the extension `kernel` to X, adds the tool `start` with these settings, and adds the hook `start_seen` on `new_mail`. Run again it changes only what differs. It refuses when X has another tool named `start`.

`.exec unset X` takes off the tool, the hook and the timer. It leaves the extension `kernel`, the helpers and `X/agent/start/`.

Exit code 0: done. 1: a call failed, and stdout names it. 2: wrong words.

## The tool

The arguments have `op`: `give`, `ls`, or `take`. Exit code 0: done. 1: refused, the reason on stdout. 2: wrong arguments.

### give

`give` takes `name`, `title`, `text`, and for a new helper `src` and, if wanted, `cwd`. `name` is a proc id of at most 64 characters.

When X's kernel does not list `name`, H is started from the source `src` with `kernel exec --name`, with its log in `log.txt`. Its cwd is `cwd`, by default X's cwd. It is refused when `src` is not one of `--src`, or X has `--max` helpers already.

When the kernel lists `name`, `src` and `cwd` are refused and H is started or woken if it is stopped or sleeping. It is refused while H has a job without a report. A proc X has no record of is taken in as standing: `take` never removes it.

The record of a new H is written, with state `nojob`, before H is started, so a proc that `give` started is never taken for a standing one, and it counts for `--max`. While a name is being given a job, another `give` and `take` on it are refused; a mark left by a killed `give` lapses after 5 minutes.

Then X sends H the letter `title` with `--keep` and topic `start:<name>`: `text`, then lines that say to reply to this letter and how. Stdout: `gave <name> job <n>`, where n is the number of the letter in X's mailbox. When H is there and the letter cannot be sent, the job's state is `nojob` and the exit code 1.

### ls

One line per job: name, state, `job <n>`, and the time it was given, or reported, separated by TABs. The states are `open`, `told`, `reported`, and `nojob`.

### take

`take` takes `name`, and `keep` or `force`. It is refused unless the job is `reported` or `force` is true.

A standing H stays; only the job is closed. Another H is removed with `kernel rm --kill`. With `keep`, and always for a job without a report, it is killed and its instance moved to `X/agent/start/taken/<name>-<n>` instead.

## A report

A job is reported by a letter from H whose `re` is the job's number, or which has no `re` and has topic `start:<name>`. No other letter counts. Without `re`, its number in X's mailbox must be higher than the job's. The hook `start_seen` records it as the letter arrives, or when `new_mail` tells of it again at a start, so reading the letter changes nothing.

## The clock

While a job is `open` or `told`, one timer `start_watch` on X rings every third of `--idle`, at least 2 seconds and at most 5 minutes apart. For each such job:

- H not listed by X's kernel: the record is dropped.
- H sleeping: nothing.
- H stopped: X is told at once.
- H running: it works when `agent status` says `busy` or its number of model calls (`agent tokens`) has grown; no answer within 10 seconds is not work. Work makes the job `open` again. When H has not worked for `--idle`, X is told.

Telling is a letter from X to itself with topic `start:<name>`, title `start: <name> idle <D>, no report on job <n>` (or `stopped`), and H's status and proc state. A job that was told is not told again until H has worked again. A job is told of at most 3 times, and the third letter says so.

While X is stopped or asleep, its helpers and timer are too.

## State

`X/agent/start/jobs.json` holds one record per job, by name: `job`, `root`, `src`, `given`, `state`, `told`, `calls`, `idle`, `idle_since`, `reported`, `standing`. It is written whole under the lock `X/agent/start/lock`. Clearing the conversation does not touch it.
