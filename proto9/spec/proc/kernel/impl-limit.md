This file is the part of the kernel spec's implementation about `--limit`: the systemd user scope that holds a limit, how it is changed while the proc runs, what counts as held, and where the standard kernel refuses a limit.

# kernel: implementation of limits

← [kernel](readme.md)

Nothing in this file is required by the spec. `--limit`, `used`, a limit under a limit: see [limit.md](limit.md). P is the proc's endpoint.

The Windows kernel cannot set a limit: every `--limit` is refused. The rest is about Linux.

## The scope

- A proc with a limit is started in a systemd user scope: `MemoryMax` with no swap, `CPUQuota`, and always `OOMPolicy=continue`. When the proc is shut in as well, the scope is around its box.
- The scope's name is `aos-limit-<first 10 hex digits of the sha1 of P's real path>-<kernel pid>-<number>.scope`. It is kept in the registry for the run, so a kernel that starts again and takes the proc back can still change it.
- It needs a systemd user session, `systemd-run` on the PATH, and the controller. Before a start, and before `set` gives a max, the kernel tries a scope with these limits, once for each value.
- The smallest `cpu` is 0.01, as in an ns list. The system keeps `mem` in whole pages.

## Changing it

`set` on a running proc looks at what is held, calls `systemctl --user set-property --runtime`, and reads the cgroup back. If something fails, it sets the old values again.

- What cannot be freed is `memory.current` less the file cache (`file` less `shmem` in `memory.stat`). `used` is `memory.current`, so it counts cache the system can take back.
- The kernel answers other calls while systemd is at work. The entry counts as one with a call on it: no `rename`, and no other `set` but `--end-behavior`.
- One whose limits were all taken away still has its scope, so a limit can be given to it again at once.

## A run that has no scope yet

A new scope is made around processes that run (`StartTransientUnit` with `PIDs`, `Delegate=yes`), and the others are moved into it. A moved process does not notice. The steps, in this order:

- **Look**: for limits below, in the registry of each kernel under P: the running procs with `--limit` or a list that limits. Any: refused. Looked at again after **move**, when those kernels are in the scope and refuse new ones.
- **Scope**: make the scope with the proc's own process in it, without limits.
- **Move**: all others, the CLIs of ecas too, until none is outside (below).
- **Limits**: set them, and read them back.
- **Registry**: write the limits, the scope's name, `uncounted`.

systemd takes a scope away once it is empty, and with it the way back. So before the first process leaves a scope, that of a CLI or of a pane of tmux for example, the kernel puts a small process of its own in it. They end after the last step, or when the kernel ends; a scope that is empty by then goes, and with a CLI's its memory limit.

What belongs to it:

- Every process with P, or a root under P, in `AOS_PROC_SELF`, `AOS_KERNEL`, or `AOS_AGENT_SELF`, those in a box too; all that descend from one; all in a session one of them leads; all in the scope of a CLI (`aos-eca-*`) that holds one.
- Not so with a scope of a CLI that is around P's own process or this kernel, as when an agent starts a tree from its shell: from it only the processes named above are taken. That CLI, this kernel, and what else runs there stay, with the CLI's limit as it was.
- Left where it is: a process in a cgroup with a limit that is neither around P or this kernel nor that of a CLI. A program put itself there.

Until none is outside:

- The whole of `/proc` is read until two rounds in a row find nothing outside. A round takes some tens of milliseconds, and a chain of programs that live a few milliseconds each slips through every one.
- So then only the cgroups they were taken from are read, for processes not seen before, every 2 ms. It is done after 20 passes in a row in which nothing new came and nothing was gone before it could be looked at: what is inside starts everything inside. Programs that are not of it may come and go there all the time; then 100 passes in a row with nothing of it are enough. After that the whole of `/proc` is read once more.
- Not done within 4 seconds: refused.

When a step fails, each process goes back to the cgroup it came from, one started meanwhile to that of the process that started it. The empty scope goes away, and a CLI has its own scope and limit as before. So it is when:

- systemd says no, or nothing for 5 seconds;
- a process cannot be moved, a CLI's too;
- a limit does not hold when read back;
- the registry cannot be written. Here the limit held for a moment.

Two cases differ:

| When | What is left |
|---|---|
| A process cannot go back | It stays in the scope, without limits, and the answer says how many and in which scope |
| The kernel is killed in the middle | The run has no scope in the registry, and those already moved are in one without limits, or with them when only the registry was missing. The next `set --limit` makes a new one and takes all from the old |

- A process in the scope of a login (`session-<n>.scope`) can be moved only by systemd (`AttachProcessesToUnit`), and not back: that is the first case above. The call works; a login's scope itself has not been tried yet.
- `uncounted` is the sum of `Pss_Anon` and `Pss_Shmem` in `smaps_rollup` of all of them before **scope**. Memory stays charged to the cgroup where it was asked for, so the system cannot count it here. What files in a tmpfs hold is not in it.

## A limit under a limit

This kernel does not do one yet. It refuses the inner limit when its own cgroup path has a name starting with `aos-limit-`. Other scopes around it, such as the one of an eca's CLI, do not count.

That stays so when the outer limits are all taken away while it runs: its scope is still there, and a limit may come back at any time. Started again without one, it can set limits.
