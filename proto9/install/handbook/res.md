Resource kernel: it says how much there is of something scarce, gives places of it in turn, and shows who holds and who waits. K is its root, X the root of whoever asks.

# what

## resource kernel

A running thing that keeps one or more resources: calls to a model, a screen, a person's attention, anything there is not enough of. You ask for a place, wait in line, and hold it as long as your request stays open; first come, first served.
Spec: `spec/proc/res/main.md#/take`
Spec: `spec/proc/res/main.md#/Whose turn it is`

## left alone

K sets no time limit on a place, no limit per asker, and never stops a holder. It counts only those who ask.
Spec: `spec/proc/res/main.md#/What K does not do`

# req

## start one

- Start a resource kernel under yours, then declare that there are 4 places of `attention`:
  `aos req "$AOS_KERNEL" kernel exec --name res --log log "$AOS_HOME/src/res"`, `aos req K res set attention --max 4 --says "things shown to the user at once"`

Mind: what is declared is kept when K stops and starts; places are not. `spec/proc/res/main.md#/Stop and start again`
Spec: `spec/proc/res/main.md#/set, rm`

## res ls, queue

- See the resources, then who holds and who waits:
  `aos req K res ls`, `aos req K res queue`

Mind: a program reads the same from the file `K/res/now.json`; check that K runs, for a killed K leaves the file. `spec/proc/res/main.md#/now.json`
Spec: `spec/proc/res/main.md#/ls, queue, status`

## res-run

- Hold a place while a command runs, waiting in line first:
  `"$AOS_HOME/bin/aos-res-run" K screen --from "$AOS_AGENT_SELF" --note "a click" -- ./click.sh`
- Do not wait: exit 75 when there is no place now:
  `"$AOS_HOME/bin/aos-res-run" K gpu=2 --from "$AOS_AGENT_SELF" --nowait -- ./train.sh`

Mind: its exit code is the command's; 125 when K gave no place, so the command did not run.
Spec: `spec/proc/res/main.md#/Hold a place while a command runs`

## res take, tell

- In a program: ask, read `place <number> <key>`, and keep the request open; closing it gives the place back:
  `aos req K res take tokens=1000 --from "$AOS_AGENT_SELF"`
- Say, in another request, what you have used up so far, or that you need less now:
  `aos req K res tell 7 <key> --spent 420`, `aos req K res tell 7 <key> --amount 500`

Mind: K stopped and you still use the thing: ask again with `--again`. `spec/proc/res/main.md#/take`
Spec: `spec/proc/res/main.md#/tell`

## move-to, drop

- Move waiting caller 17 first, or send it away with a reason it reads:
  `aos req K res move-to 17 --from "$AOS_AGENT_SELF"`, `aos req K res drop 17 not today --from "$AOS_AGENT_SELF"`

Mind: only one that waits; a holder is not moved or dropped.
Spec: `spec/proc/res/main.md#/Decide who goes first`

## hold, go

- Give no more places of a resource, holders keep theirs; then give them again:
  `aos req K res hold screen`, `aos req K res go screen`

Spec: `spec/proc/res/main.md#/hold, go`
