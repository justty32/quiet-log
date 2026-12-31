This file covers the "limit" branch of the kernel spec: `exec --limit` and `set --limit` cap what a proc and all under it use together, also while it runs; details are at the end.

# kernel: limit

← [kernel](readme.md)

`exec`, `start`, `wake`, proc id, instance: see main. `set`: see [set.md](set.md); `ls -j`: see [ls.md](ls.md). The ns list: see aos-spec/proc/ns. X is the kernel's endpoint.

## Limits of a proc

A proc may have limits. Each has a name and a max. It covers the proc and everything started under it, together. When the proc is a kernel, or an agent that carries kernel, that is every proc below it: they share one pool, and what one does not use the others can.

A limit is a ceiling. It sets nothing aside: the limits of several procs may add up to more than there is.

Without `--limit` a proc has none of its own.

## The names

| Name | `<max>` | Past it | `used` in `ls -j` |
|---|---|---|---|
| `mem` | A size: `12G`, `500M`, `64K`, or a number of bytes | One that asks for more gets none, or the system kills a program under the limit, usually the biggest, which need not be the one that asked. The others go on | Bytes now |
| `cpu` | CPUs: `6`, `0.5` | All under it run slower; nothing is killed | None |

A max is above 0. What the rest of this file says holds for every name.

## exec --limit

`exec --limit <name>=<max> <target>`: start this proc with that limit. It may be repeated.

```
X kernel exec --name team --limit mem=12G --limit cpu=6 $AOS_HOME/src/kernel
```

The limits stay with the proc: `start`, `wake`, a start again after it ended by itself, and waking when the kernel starts again all set them anew.

A limit that cannot be set is never left out silently: the proc is not started, and the answer says which limit and why.

## set --limit

`set <id> --limit <name>=<max>` changes that limit or adds it; the others stay. `--limit <name>=` takes that one away. `--limit ''` takes away all the proc had and all given before it on the line.

- On a stopped or sleeping proc it counts from the next start.
- On a running proc it counts at once, with no new start, and is kept for the next starts. When the answer comes, it holds. This is so for one started without a limit too: see the next section.
- A max below what is in use and cannot be given back is refused: the caller lets something end first. So lowering a limit is not a way to kill.

```
X kernel set team --limit mem=16G
X kernel set team --limit mem=12G
refused: team holds 13.1G mem that cannot be freed, asked 12G
```

## A running proc that has no limit yet

`set <id> --limit <name>=<max>` on it brings the proc and everything under it, as they run, under one limit. Nothing is stopped or started again, and what they start from then on is under it too.

- All of it comes under the limit or nothing does. When it cannot be done, the call is refused, and all of it goes on as before.
- What they held before is not counted. So together they may hold more than the max, by as much as they still hold from before. `ls -j` says how much that was at that moment (`uncounted`). From the next start everything is counted.
- An eca's CLI that runs comes under it like everything else, and from then on has no memory limit of its own, as one started there. When one had, the answer says so on stdout: how many, and whose.
- When something under it has a limit of its own, from `--limit` or from a list, it is refused; the answer names all of them.

```
X kernel set team --limit mem=12G
refused: under team these have a limit of their own, which one around them all would end: db (cpu), web (mem): take those away first
X kernel set team --limit mem=12G
note: 1 running CLI had a limit of its own, which is gone: only the limit of team holds now: dev
```

## A limit under a limit

A limit given to a proc under a kernel that is under a limit itself holds inside the outer one: what is used counts in both. A kernel that cannot do this refuses the limit; it never sets it beside the outer one.

Procs with no limit of their own can always be started there. They share the outer one.

## Not together with a list that limits

An ns list may limit use too (`mem`, `cpu`); those limits stay as they are while the proc runs. One proc has its limits from its lists or from `--limit`, not from both: when one of its `--ns` files or `X/kernel/ns.json` limits use, `--limit` is refused, whichever names they give. A list that limits no use goes with `--limit`.

A limit shuts nothing in.

## Details

### Limits of a proc

- Only who can send X requests can change a limit. A proc shut in that cannot reach X cannot raise its own; it asks someone who can.
- One not shut in has the rights of the account and can get around its limit. There a limit holds off accidents, not intent.
- `rename` keeps the limits, `rm` drops them, and `exec --like` copies them. An added proc has none.
- A proc whose own process is killed past a limit has ended by itself: `--end-behavior` counts.

### The names

A new name is one more row of this table. Everything else in this file stays as it is.

### exec --limit

- A name this kernel does not know, a `<max>` that does not fit (0 or less too), or no `=`: exit code 2, and the answer lists the names it knows. `exec` also refuses an empty `<max>`.
- A name given twice: the later one.
- A max above what the computer has is accepted.
- A limit that cannot be set: `exec`, `start`, and `wake` return exit code 1. For a proc woken by the kernel or started again after it ended by itself, it is as when an ns list cannot be applied. `exec --stopped` does not check it; the next start does.
- With `exec --like`, given `--limit` flags replace all the copied ones.

### set --limit

On a running proc, `--limit` and `--end-behavior` may be given, together too; anything else beside them is refused as `set` says. Either all of it changes or nothing: when a limit cannot be set, or the registry list cannot be written, the old limits hold again.

Refused with exit code 1, nothing changed:

| When | The answer, for example |
|---|---|
| Too much is held | `refused: team holds 13.1G mem that cannot be freed, asked 12G` |
| This kernel or this computer cannot set it | Which limit, and why |

- Between the look at what is held and the change the use may still grow. Then what "Past it" says happens.
- Two calls at the same time are taken one after the other. Other calls to X are answered meanwhile.

### A running proc that has no limit yet

- "Too much is held" is judged here by all that they hold, though it will not be counted.
- What they start while the call is at work comes under the limit as well. When they start programs faster than this kernel can bring them under it, the call is refused.
- Not found, so left outside: a program whose parent has ended, that has a session of its own, and that no longer has the env variables of aos. Nothing shows whose it is.
- Left outside too: a program that something other than aos has put under a limit of its own. One started there would be outside as well.
- Once all its limits are taken away, `uncounted` stays, and a limit given again counts as before.

### A limit under a limit

A refusal returns exit code 1 and says that this kernel is under a limit. A list that limits use is refused in the same way there, `X/kernel/ns.json` too.

### Not together with a list that limits

`exec` and `set` refuse with exit code 1, also when `set --ns` brings the list. The lists are read again at each start: one that limits use by then stops that start. The answer names the file: `the ns list /w/a.json of team limits mem: take it out, or drop --limit`.
