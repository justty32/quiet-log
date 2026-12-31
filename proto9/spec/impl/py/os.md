This file covers the branch "on unix and on Windows" of the Python implementation spec: system differences and how Python code handles them.

# py: on unix and on Windows

← [py](readme.md)

Other specs define requirements for every system. This branch explains how Python code meets them on unix and Windows. Read it before opening socks, starting programs, or checking executability.

sock, pointer file, "Cannot connect": see aos-spec/base/req. Executable file: see "What an executable file is" in aos-spec/base. Entry, module: see main. The Windows behavior follows the `win-proc` prototype, which is not in this repo.

## One module holds what differs

Keep system-specific code in the bottom layer, `lib/base/plat/`, with one face module per family. Only one module checks the system (`os.name`, `sys.platform`): `plat.py`. It picks the backend of each family; the rest calls the face.

The families are `file`, `hold`, `proc`, `view`, `chan`, `box`, `limit`, and `screen`. What a machine may lack has a name. This list is closed; `plat.why_not(name)` says why a name is missing, and `lib/base/plat/platcaps` prints all of them.

| Name | Family | Meaning, as a refusal prints it |
|---|---|---|
| `held` | `hold` | a folder held so that what was checked is what is used |
| `link-dir` | `file` | a link to a folder |
| `link-file` | `file` | a link to a file |
| `fifo` | `file` | a named pipe as a file |
| `caller` | `chan` | which process is at the other end of a connection |
| `ask-stop` | `proc` | telling a process that takes no requests to stop |
| `proc-env` | `view` | reading a variable of another process of the same user |
| `sh` | `proc` | a POSIX shell to run scripts |
| `terminal` | `proc` | a terminal that can be put in raw mode and drawn on |
| `box-files` | `box` | a box that hides or write-protects files |
| `box-net` | `box` | a box without the network |
| `box-procs` | `box` | a box that sees only its own processes |
| `box-nested` | `box` | a box inside a box |
| `limit-mem` | `limit` | a memory limit on a process tree |
| `limit-cpu` | `limit` | a CPU limit on a process tree |
| `screen` | `screen` | a terminal that stays and can be read and typed into |

## Opening and connecting to a sock

| Job | On unix | On Windows |
|---|---|---|
| Listen | A `socket.AF_UNIX` socket bound to the file | A TCP socket bound to `('127.0.0.1', 0)` with `SO_EXCLUSIVEADDRUSE`; then write the pointer file. Python there has no `AF_UNIX` |
| Connect | `connect` to the file | `socket.create_connection(addr, timeout=1)`, then send the token line |

unix callers connect to pointer files the same way as Windows callers. After connecting, remove the timeout: the 1-second limit applies only to connecting.

## Files

- Write text with `newline='\n'`: Windows defaults convert `\n` to `\r\n`, but lines such as those in `state` must end with `\n` alone.
- Windows refuses to replace or remove open files. On `PermissionError`, retry `os.replace` and `os.remove` for up to 2 seconds.
- Windows has no `os.mkfifo`; do not open `.in` or `.out` there.

## Running programs

| Job | On unix | On Windows |
|---|---|---|
| Check executability | `os.access(path, os.X_OK)` | Check the first two bytes for `#!`, or whether the extension is in `PATHEXT` (the system starts such a file itself); `os.access(path, os.X_OK)` is true for every file |
| Run a `#!` file | The system reads `#!` | Read the `#!` line and start its program with `subprocess`; the system rejects the file itself (WinError 193) |
| Hand over to a program | `os.execv` | `subprocess.run`, then return its exit code |
| A command in `bin/` | A link to the entry, or the entry itself | `<name>.cmd`, one line running the entry with python |

Windows has no `os.fork`, `os.setsid`, `os.killpg`, or `fcntl`. It also has no catchable SIGTERM: tell a proc to stop with the request `ctl stop`.
