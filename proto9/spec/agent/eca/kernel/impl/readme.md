This file is the entry of the eca kernel spec's implementation file: the standard eca kernel's and eca-run's own choices, which the spec does not require.

# kernel: implementation

← [kernel](../readme.md)

Nothing in this folder is required by the spec. Another eca kernel may choose differently, have no limits, or measure nothing (see aos-spec/impl/std). Below, K is the standard eca kernel.

## Contents

| Group | Name | What it is |
|---|---|---|
| Main | [main.md](main.md) | The source folder and command, the files under K, the key and the scope line, stopping, standard limits and `limit set`, readings, judging, measuring, the ledger, what it does not do; details at the end |
| Branch | [run.md](run.md) | `aos-eca-run`, the program in front of every CLI start: getting and keeping a slot, the 30 seconds, starting the CLI in a systemd scope, exit codes, signals, `X/eca/slot`, telling a caller inside a held slot; details at the end |
| Branch | [cap.md](cap.md) | The memory caps: the calls `eca-kernel get cap` and `set cap`, the file `caps.json`, when a change counts, a wrong file, old `"kill"` rows in `limits.json` |
| Branch | [mem.md](mem.md) | The memory cap of each CLI and what it starts: 8G or what `caps.json` says, telling the agent of repeated kills, under a `mem` or `cpu` cap that is there already, when it cannot be set; details at the end |
| Branch | [total.md](total.md) | An optional cap on the memory all ecas of one eca kernel use together: where it holds, changing it, who is killed, how it is told and shown; details at the end |
| Branch | [stat.md](stat.md) | Live snapshots of individual scopes and the kernel's load, separate from limit readings |

Runnable files: none. The implementation is in `proto9/lib/agent/eca/kernel`.
