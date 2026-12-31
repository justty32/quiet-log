This file is the "total" branch of the standard eca kernel's implementation file: an optional cap on the memory all ecas of one eca kernel use together, off unless `caps.json` has it; where it holds, changing it, who is killed, how it is told, and when it cannot be set; details are at the end.

# kernel: the limit on all ecas together

← [implementation](readme.md)

Nothing here is required by the spec. The cap of each CLI, telling the agent: see the branch [mem.md](mem.md). `caps.json`, `K eca-kernel get cap` and `set cap`: see the branch [cap.md](cap.md). Below, K is the endpoint of the eca kernel, and X the agent's endpoint in `AOS_AGENT_SELF`.

## The limit on all ecas together

Without it, which is the default, only the cap of each CLI holds, and all of them together may use more than the computer has. `all` in `caps.json` sets it:

```
K eca-kernel set cap --who all --mem 40G
```

- It counts every CLI K gave a slot.
- It is a limit of the system on the CLIs and everything they start, with no swap. The cap of each CLI holds beside it; the first one reached counts.
- It never makes a caller wait and never refuses one.
- It holds for one eca kernel. Those of another K on the same computer, and CLIs without an eca kernel, are neither counted nor killed.

## Where it holds

While it is set, the scope of each CLI is made in a slice of K's own, under `aos-eca.slice`: `aos-eca-<first 10 hex digits of the sha1 of K's real path>.slice`. K gives that slice `MemoryMax=<bytes>` and `MemorySwapMax=0`; `aos-eca.slice` itself, which every eca kernel of the account shares, never gets a limit.

These CLIs stay outside of it, and are not counted:

- One started before the cap was set, such as an open screen's: a scope cannot change its slice. It comes under the cap when its CLI is next started.
- One that has no scope (see [mem.md](mem.md)): under a cap around more than its agent, in a box, under a kernel's `--limit` (aos-spec/proc/kernel/limit; that one counts it), or a Windows program. X's log says so, once for each reason.

An agent whose own list (aos-spec/proc/ns) has a `mem` smaller than the CLI's cap is counted: while this cap is set, its CLI leaves that cap for a scope of its own, with that `mem` and `cpu`.

## Changing it

| Change | Counts |
|---|---|
| Set where none was | For each CLI started from then on |
| Another size | At once, for every CLI under it, running or not |
| `mem=none` or `mem=`, or `all` taken out of the file | At once: nothing holds them together any more |

- With `set cap`, at once is before its answer; after a change to the file by hand, at the next `take` or `queue`, at most 10 seconds later.
- Set below what is used now, the system kills the biggest programs at once until the rest fits.
- A wrong `caps.json` takes it off: the defaults are in force (see [cap.md](cap.md)). A broken limit table changes nothing here.
- When K stops, the cap stays on the CLIs that run on. When K starts, it makes the slice agree with the file again. K takes the cap off its slice when it stops and nothing runs there.

## Who is killed

When all together reach the cap, the system kills the biggest single program among all of them, whichever eca started it; the others go on. So an eca can lose a program, or its CLI, while within its own cap.

It is told as a kill of the CLI's own cap is, with the same counts and times (see "Telling the agent" in [mem.md](mem.md)), but the words name this cap and say that the agent's own was not what was reached. When the CLI itself is killed, the reason of the failed round is: `killed for memory: all ecas together reached their limit of 40G (not claude's own limit); claude was the biggest program`.

## Seeing it

The first line of `eca-kernel queue` has one more part, only while it is set: `all ecas mem <bytes now>/<max bytes>`. After it comes `, <n> outside` when n held slots run outside it, or `, not in force` when it could not be set.

## When it cannot be set

The CLIs start all the same, each with its own cap, as they would without this one. K's log says why, once for each reason, and the answer of `set cap` has the same line. K tries again once a minute, and at the next change.

## Details

### The limit on all ecas together

- Why the system and not K: K could only look every few seconds, and a runaway program takes gigabytes in one.
- Why a slice of K's own: `aos-eca.slice` holds the CLIs of every eca kernel of the account, also those of trees made for a test. A cap there would let one tree kill the programs of another.
- Why only while it is set: the slices beside each other share the cpu evenly, so a slice for each K always would give one CLI of a small tree as much as all of a big one.
- `<bytes now>` is what the system counts against the limit: `memory.current` of the slice, with file cache it can take back. So it differs a little from the sum of the lines below it.

### Changing it

For example:

```
K eca-kernel set cap --who all --mem 48G
K eca-kernel set cap --who all --mem none
```
