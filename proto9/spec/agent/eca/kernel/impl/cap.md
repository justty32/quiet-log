This file is the "cap" branch of the standard eca kernel's implementation file: the calls `eca-kernel get cap` and `set cap` and the file `caps.json`, which hold the memory cap of each CLI and of all together; when a change counts, a wrong file, old rows in `limits.json`.

# kernel: the memory caps

← [implementation](readme.md)

Nothing here is required by the spec. `limits.json`, `limit set`, `--from`: see [main.md](main.md). Below, K is the endpoint of the eca kernel.

## eca-kernel get cap, set cap

`get <name>` and `set <name>` read and write the variables of the eca kernel; `cap` is the only one now.

The memory cap of each CLI, and that of all CLIs K gave a slot together, are not limits of the table: they are in `K/eca-kernel/caps.json`, their sizes written as in a kernel's `--limit` (aos-spec/proc/kernel/limit). What they cover: see the branches [mem.md](mem.md) and [total.md](total.md). The file is a JSON object:

```
{"each": {"mem": "8G"}, "all": {"mem": "40G"}, "/home/u/aos/run/kernel/procs/opus": {"mem": "16G"}}
```

| Key | Whose cap | When not there |
|---|---|---|
| `each` | Every CLI, each its own | 8G |
| `all` | All CLIs K gave a slot, together | none |
| An agent's root (absolute path, as given with `--from`) | The CLI of that agent; comes before `each`, larger or smaller | `each` holds |

The one name is `mem`. Its max is a size (`"8G"`, or a number of bytes) or `"none"`: no cap.

- `K eca-kernel get cap` prints the caps in force, a line each, TAB between: whose, `mem=<max>`, and `file` or `default`. Then, in parentheses, what is wrong, if anything: a bad file, an old row.
  ```
  each	mem=8G	default
  all	mem=none	default
  /home/u/aos/run/kernel/procs/opus	mem=16G	file
  ```
- `K eca-kernel set cap --who <who> --mem <size>` sets one; `<who>` is `each`, `all` or an agent's root. `--mem none` is no cap. `--reset` in place of `--mem` takes it out: back to the default, an agent back to `each`. `--from <name>` as with `limit set`. It answers one line: `cap: each mem=16G (was mem=8G, default)`.
- Exit code 2: a wrong call (no `--who`, not exactly one of `--mem` and `--reset`, a word or flag it does not take, a wrong `<who>` or size; also an unknown name after `get` or `set`). 1: the file cannot be read, is wrong and stays so, or cannot be written. Nothing changed then.
- A change of `each` or of one agent counts from the next CLI started. One of `all` counts at once; set by hand in the file, at the next `take` or `queue`, at most 10 seconds later. Below what is used now, the system then kills the biggest programs.
- A wrong `caps.json` touches neither the limits nor the start of a CLI: the defaults are in force (each 8G, all none, so an earlier cap for all is taken off), and K's log and `get cap` say why, in one line.
- An old row with `"then": "kill"` in `limits.json` is not in force and does not break the table; the other rows judge as ever and keep their numbers. K's log says so once and names the command that sets the same cap; `get cap` shows it; `limit set` on it answers 2 with the same. Take the row out by hand.
