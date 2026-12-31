On Windows: commands run in PowerShell, with the tool `powershell`. The lines of the other pages are written for sh; most work as they stand. What to change, and what is missing there.

# type

## as written

`"$AOS_HOME"`, `"$AOS_AGENT_SELF"`, `"$AOS_KERNEL"` and `"$AOS_USER_KERNEL"`: the tool sets these four. A path with `/` is fine for aos and PowerShell; some Windows programs (`findstr`, `cmd`) read `/` as an option, so write `\` for them.

Mind: every other variable of the environment is `$env:NAME`. Without `env:` it is empty, and no error says so.

## change

- Leave out `< /dev/null`: PowerShell refuses the whole line, and stdin is closed already.
- Send JSON by stdin, in single quotes; as an argument it loses its double quotes:
  `echo '{"path": "a.txt"}' | aos exec $AOS_HOME/tool/base/read_file`
- Put `&` before a program whose path is in quotes:
  `& "C:\Program Files\Git\cmd\git.exe" status`
- For `a && b` write `a; if ($?) { b }`. For `grep` write `Select-String`; for `jq`, `ConvertFrom-Json`; for `while read`, `foreach`.
- Write a text file with the file tools: `>` writes UTF-16.

## paths the file tools refuse

- A share of another computer (`\\host\share\x`) or a device: `PathBad`. That holds for an install or an agent folder on a network share too, unless it is under the cwd or a folder given to the tool.
- To write: a name Windows does not keep as written, such as `con`, `x.` or `a:b`.

# differs

## background

Nothing a command started stays when the command ends, also not with `Start-Process`. What is to stay is started through a kernel:
`aos req "$AOS_KERNEL" kernel exec --name worker --log log.txt <folder>`
Its output is in `log.txt` in its root, `$AOS_KERNEL/kernel/procs/worker`; without `--log` it is not kept. Stop it with:
`aos req "$AOS_KERNEL" kernel kill worker`

## killed

A program without a stop handler is ended at once and not asked first. So a log can say `SIGKILL` where Linux says `SIGTERM`; it means the same.

## cpu of a proc

`kernel ls` counts the processes that run now. The work of short ones that ended between two looks is not in it, so the number can be too low.

## a caller that left

A request from a program in a box, or from WSL, does not say who calls. When such a caller sent its whole input and then left, the answer is still worked out to its end, and nobody gets it.

# missing

## a box in the box

A command of `powershell` runs in the agent's own box, if it has one, and in none of its own. So it can reach the agent's own instance folder. Do not change anything there but by request.

## sh

The tool `shell`, a hook written as an sh line, and a decl file without `use` need sh or bash. `shell` answers `shell: error: NotHere ...` and has run nothing; it will never run here, so do not try again. For the others name a program that is there.

## the guard of eca

It judges Bash steps only, not PowerShell ones, and has no time limit of its own yet. If it hangs, the step waits until Claude Code gives the hook up (600 s, from its documentation) and then goes on, not judged.
