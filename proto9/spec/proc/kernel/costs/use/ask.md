This page defines the lines each kind of proc writes, how a kernel asks those below it, and what it does with a proc that cannot answer.

# use: asking below

← [use](readme.md)

The question and the fields are in [readme.md](readme.md); holes and folding are in [fold.md](fold.md).

## Lines of each kind

A process kernel writes for itself and for each proc it started:

- a `proc` line (`state`, `since`);
- a `cpu` line (`spent`, `usec`) and a `mem` line (`used`, `B`: resident less shared). An ended proc has these only while processes of it are left. The CPU of an ended run goes to `gone`, and may take one more look to do so.

A process belongs to the proc its environment names, else to the nearest above it, and is told once.

Process kernels, llm kernels and eca kernels call no model themselves: for their own root they tell `tokens in` and `tokens out` as 0.

An eca kernel and an llm kernel start no proc, so they write no `proc` line for others. A caller's line has `who` = the name `queue` prints, part `own`, and `state` (`held`, `orphan` or `waiting` at an eca kernel; `running` or `waiting` at an llm kernel); `since` is when the slot was given or the call sent, else when it came.

| `what` | At | Lines |
|---|---|---|
| `slot <cli>` | eca | a total (`who` `null`, `sum: "who"`, `max` if a limit for everyone together stops); one for each holder and waiter (`used` 1 or 0, `note` = how). `slot` alone: the total for a limit without `cli` |
| `mem` | eca | the bytes of the held slots (`sum: "held"`), per holder and a total (`max` likewise) |
| `call` | llm | a total (`who` `null`, `sum: "who"`, `max` calls sent at once); one for each call running or waiting (`used` 1 or 0, `note` = the model) |

An agent that carries llm answers these `call` lines, with those of its kernel when it carries kernel too.

A plain agent answers the question too, with its own lines and those of its records; it does not list the format, so its kernel reads its record. A script offers what it writes in its record.

## One counter per thing

So that nothing is counted twice:

| `what` | Counted at | Elsewhere |
|---|---|---|
| `tokens in`, `tokens out` (unit `token`) | the spender | an llm kernel tells `tokens served in`, `tokens served out` with `sum: "who"` |
| `attention chars`, `attention asks` | the user node, one line per asker: `kernel` = user node, `who` = asker | the kernel above puts the line under the direct child whose root holds `who`; with an asker outside, it passes the line up |
| `quota <account> <window title>` | any eca on the account | `sum: "same"`, unit `%`, `max` 100 |

The `<account>` of `quota` is a name for telling accounts apart, never a login or an address.

Lines per asker keep their `who` at the user node in every `--by`; the kernel above places them. Where a keeper gives lines per asker, a proc in the same answer without a line has 0: it is no hole.

## Asking below

Listing a format in `interfaces` means "ask me live"; not listing it means "read my record". A proc may answer a format it does not list (a plain agent does), and its kernel does not ask it.

A kernel asks each running proc it started whose `meta.json` has `{"format":"kernel.use/v2","via":"readings"}` in `interfaces`, all at once, each with `-t` 0.8 of its own; with its own `-t` under 0.05 it asks none. It passes `--what` on, and `--by total` for `total` and `child`, `--by proc` for `proc`.

A reply is taken only whole, in time, at most 1 MiB, every line of this format with `kernel` the proc's root or below it. The kernel sets `who` of what it folds itself. `cpu`, `mem` and `proc` are believed only from a kernel that measures them.

A proc that gives `own` lines gives those it makes itself and those of the records in its `use/`, except `below.json`.

- A reply with a `cpu` or `mem` line without `sum` for the proc's own root tells that proc's processes. The asking kernel then writes of them only the `proc` line and, for a proc shut in namespaces, `cpu` and `mem` of the processes around it that it cannot see (those in the asking kernel's mount namespace). These are part of the proc's `own`, in series of their own. Otherwise all below the proc is counted as that proc.
- The asking kernel writes the `proc` line of its direct child itself; it does not repeat the child's own.

**From the record.** A proc that does not list the format is told from its record ([record.md](record.md)). A proc that lists it and gives no whole reply in time, or is not asked, is told from its record too: each line has `state` saying why, the record's old `at`, and counts in `lacks`. A word the record has nothing for gets a hole line with that state. A kernel told from its record cannot be split: in `proc` its `below` and `gone` lines stand for those below it.

## A proc that cannot answer

`X/kernel/conf.json` may hold `"use_silent"`, saying what X does with a proc it started that offers nothing:

| Value | What happens |
|---|---|
| `"empty"` (default) | the proc runs, its place in the answer is empty, nothing of it is in any sum |
| `"stop"` | a proc that 30 seconds after its start is still running, does not list the format and has no record is stopped as `kill` does, and the kernel's log says why |

It is read anew each time. A value that does not fit counts as `"empty"`, and the log says so.
