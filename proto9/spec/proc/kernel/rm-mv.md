This file contains a branch of the kernel spec: `rm --mv`, how the instance of a proc gets to a folder the caller names, when that is refused, and what is left when it fails.

# kernel: rm --mv

← [kernel](readme.md)

proc, instance, `kernel/procs/`: see [main.md](main.md). Below, P is the instance of the proc (`X/kernel/procs/<proc id>`), and `<folder>` is the first argument of `rm --mv <folder> <proc id>`.

## One rename

The instance is moved to `<folder>` by one rename, so all or nothing. Bringing it back is not offered.

## Another file system

Where one rename cannot do it, the instance is copied, checked, and only then deleted at P. That is so on another file system, and in a kernel shut in: there each path its list names counts as one of its own.

- The copy is made beside `<folder>` as `<proc id>.part-<random>` and is renamed to `<folder>` once it is whole: the same names, kinds, modes, modification times, link texts, hard links among its files, and bytes as P.
- Links are copied as links. Sockets and FIFOs are made anew. A hard link to a file outside P becomes a file of its own.
- Until then the proc is on the list and P is unchanged. Calls that would start, move or delete it are refused.
- When the copy fails, it is deleted and the call is refused, nothing changed; calling again starts over. It fails when there is no space, something in P cannot be read, there is a mount point in P, the other file system cannot keep modes or links, P changes meanwhile, or the kernel stops.
- When part of a failed copy cannot be deleted, the reply names it.
- When P cannot be deleted at the end, the exit code is not 0 and the reply says so: the proc is off the list and whole at `<folder>`. What is left at P is for the caller to delete.

## Refused

Refused, exit code not 0 with the reason in English on stdout, and nothing changed, when:

- the proc was added, or is `running`;
- a call on it has not finished replying;
- something under P is alive;
- P is not a folder;
- `<folder>` is relative (exit code 2), exists, has no parent folder, is where a kernel keeps instances (`.../kernel/procs/...`), or is inside a shut-in instance;
- P has no record itself but is in a shut-in instance.

`--mv` with `--kill` returns exit code 2.

## Kept shut in

A kept shut-in instance stays marked: those outside go on treating it as shut in, and no link in it is followed.
