Shut in: you run in a namespace, and only what a list names is there for you. What you can and cannot do from inside, and what to ask for. How to shut one in is on the page kernel-agent.

# what

## list

What you got is in `$AOS_AGENT_SELF/ns/list.json`, which you can read and not change. No such file, or only `mem` and `cpu` in it: you are not shut in yourself, but what holds a kernel above you holds you too.
Spec: `spec/proc/ns/main.md#/The record is at X~1ns~1list.json`

## rest

`"rest": "hidden"` is the usual one, and this page is about it: a path no list names looks missing or empty. So "no such file" may mean "not named".
Spec: `spec/proc/ns/main.md#/fs: which paths can be seen`

# can

## files

Read what `ro` names and write what `rw` names. Without being named you can write your own root, your working folder and `/tmp`, and read `$AOS_HOME` and the system's programs.

Mind: `/tmp` is yours alone and emptied at each start. Keep nothing there.
Spec: `spec/proc/ns/main.md#/What fs always gives`

## network

As outside, unless the list says `"net": "off"`. Then nothing outside this computer is reached; a sock the list names still works.
Spec: `spec/proc/ns/main.md#/net: network`

## ask yourself

Requests to your own root work, timers too: a timer can wake you with `say`, or run a program inside your box.
See: `doc/handbook/timer.md`

## mail

Send letters to each agent whose `agent/mail/door` the list names, with `mail_send` or `agent mail send`. Others can write to you whatever your list says.
Spec: `spec/proc/ns/kernel.md#/The kernel is a path like any other`

## a model

Call the models of an llm kernel L when the list names `L/llm/door`; it takes `call`, `models`, `presets`, `status` and `help`.

- See the models:
  `aos req L/llm/door models`

Mind: no pictures through the door.
Spec: `spec/llm/kernel/door.md#/Words`, `spec/llm/kernel/door.md#/What a call may bring`

## agents under you

Add the kernel domain and start them (page kernel-agent). They get at most what you have, and all of you share one pool of `mem` and `cpu`: what one does not use, the others can. You cannot give one of them a `mem` of its own from inside; its start is refused. An `fsm-text` works there, its model through a door your list names, its tool `shell` too.

Mind: not tried: an eca under a shut-in agent.
Mind: `kernel rm --mv <folder> <id>` also moves a stopped one to a folder your list names in `rw`, by copying. A kernel started before the version of 2026-12-27 refuses that (`another file system`; nothing is changed): copy it there with `cp -a` first.
Spec: `spec/proc/ns/main.md#/Only narrower`, `spec/proc/ns/main.md#/mem and cpu: usage limits`

# cannot

## other agents

You do not see them and cannot ask them anything, the kernel over you included, unless the list names their sock. A door lets you write or call a model, no more.
Spec: `spec/proc/ns/kernel.md#/The kernel is a path like any other`

## attention

`$AOS_USER_KERNEL` is empty when nobody named a user node for you, and a node named but not in your list is not reached. Then ask on your screen, or write to the user's mailbox if the list names its door.
Spec: `spec/agent/attention/as-attention-reach.md#/Stop, start and shut-in askers`

## your own list

You cannot change it, and a change to it made outside counts only from your next start (`mem` can be raised sooner, see `more than the limits`). A link to a hidden path does not open it.
Spec: `spec/proc/ns/main.md#/Shutting in`

## the user's session

`systemd-run --user` finds no bus, so you cannot set limits with it; the ones in your list hold for all you start.
Spec: `spec/proc/ns/main-detail-fs.md#/fs: which paths can be seen`

## logins and keys

What lies in the home folder is not there unless named: ssh keys, git's name and logins, tool settings. Env names pass only when the list names them, or by default a few such as `PATH`, `HOME` and `AOS_*`: no keys or tokens.
Spec: `spec/proc/ns/main-detail.md#/env: environment variables`

## devices and sound

A device is there only when `rw` names it and it was plugged in when you started. Sound is a sock: the list must name it, and the env name that finds it.
Spec: `spec/proc/ns/main-detail-fs.md#/What fs always gives`

## what comes later

A disk mounted outside after your start is not seen. A single file named by itself goes stale when it is replaced outside; a named folder does not.
Spec: `spec/proc/ns/main-detail-fs.md#/fs: which paths can be seen`

## the shell tool

The tool `shell` of an agent that is shut in itself gets less than the agent: no network and no `aos req`, unless the list has `"shell"`. A CLI's own shell is not that tool and gets what the CLI has.
Spec: `spec/proc/ns/main.md#/shell: the shell tool`

## more than the limits

When the `mem` pool is full, the system kills the program that uses most, which need not be the one that asked last. From inside you see no reason, only that it is gone. Past `cpu` all only run slower.
Somebody outside can change `mem` while you run, with no new start (`aos req <root of the kernel> kernel set <id> --limit mem=<size>`): when it is too little, ask.
Spec: `spec/proc/ns/main.md#/mem and cpu: usage limits`

# do

- Something is missing: say to whoever keeps your list which path, read or write, and what for. Write down first what you must not lose: your start again closes your screen and breaks off your round; your conversation stays.
- Install tools into a folder you can write: installers that aim at the home folder fail, writes there are refused at once.

See, for the one who keeps the list: `doc/handbook/kernel-agent.md#/let a shut-in agent see one more folder`
