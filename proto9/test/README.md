The tests of aos: `./run` installs this checkout into a scratch folder and runs them all, in about a minute.

# proto9/test

← [proto9](../README.md)

- `./run` runs everything; `./run guard.sh boot.sh` only those. `--keep` keeps the scratch folder.
- It works under `~/aos/scratch/` and in a systemd user scope of at most 8 GB. Without a systemd user session that counts as skipped: add `--allow-skip`.
- Exit code: 0 all passed; 1 something failed, was skipped or was left running; 2 bad use.
- No real model is called: `stub/` holds the stand-ins.
- `*.sh` is one topic each, and the first line says what it guards. `fit.sh` checks running things against the specs.
- `plat/run` tests the layer that talks to the operating system, without starting a tree. `win/` runs on Windows only.
