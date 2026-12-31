Blueprint: a short Python file that lists running things (which, under whom, from which source, with which limits), and `aos-blueprint`, which builds what is missing of it. R is the kernel to build under: yourself if you carry kernel, else `$AOS_KERNEL`, or a top root.

# what

## when

- Use it for two or more procs that belong together, that you will set up again (another folder, another computer, after a mishap), or that somebody must be able to read as one file.
- One agent, once: `kernel exec` (`doc/handbook/kernel-agent.md`). One job with a report: the tool `start` (`doc/handbook/tool.md#/what/start`).

## file

It calls `blueprint({<proc id>: proc(<source>, ...), ...})` once; `procs={...}` in a `proc` lists what sits under it. All words are at the head of each function in `$AOS_HOME/lib/blueprint/aos_blueprint.py`: `proc`, `src` (a source folder of your own, made from another), `ref` (the root of another proc of the file), `var` (a value given with `--var`).

# example

An llm kernel with a limit, and two agents that call it. It runs as it stands, on the shipped fake model; for real answers put a folder with your own models in place of `$AOS_HOME/src/llm`, and one of its names in place of `fake`.

`team.py`:

```python
from aos_blueprint import blueprint, proc, ref, src, var

worker = src('worker', '$AOS_HOME/src/fsm-text', llm='$AOS_HOME/bin/aos req $AOS_LLM_KERNEL llm call --model fake')
calls = {'cost': 'calls', 'who': 'all', 'per': 'day', 'max': 200, 'then': 'refuse'}
blueprint({
    'llm': proc('$AOS_HOME/src/llm', limits={'llm': [calls]}),
    'reader': proc(worker, cwd=var('work'), env_set={'AOS_LLM_KERNEL': ref('llm')}),
    'writer': proc(worker, cwd=var('work'), env_set={'AOS_LLM_KERNEL': ref('llm')}),
})
```

In the folder where `team.py` is:

```
mkdir -p src work                               # src: where src() folders are written; work: where the agents work
set -- team.py "$R" --src "$PWD/src" --var work="$PWD/work"
aos-blueprint show "$@"                         # read it before you build
aos-blueprint build "$@"
aos req "$R/kernel/procs/llm" llm limit ls
aos req "$R/kernel/procs/reader" agent ask 'are you there?'
```

# exec

- See what it would do, in order; looks at nothing, so it says the same before and after:
  `aos-blueprint show team.py R --src S --var work=W`
- Check everything, then make what is missing; one problem, and nothing at all is done:
  `aos-blueprint build team.py R --src S --var work=W`
- Write a blueprint of what runs under R (what it cannot write it says in comments):
  `aos-blueprint read R > now.py`
- Take away what the file lists, history and all; a proc that is not the file's or holds others stays:
  `aos-blueprint destroy team.py R --src S --var work=W`
- All flags and exit codes:
  `aos-blueprint --help`

Mind: exit 1 means it stopped part way or left something; what was done stays. Read the lines, mend it, and run it again.
Mind: `destroy` deletes the agents' folders. Save what you need of them first (`doc/handbook/agent-history.md`).

# build again

Running `build` again is safe. Each line begins with what happened:

- `done`: it was missing and is there now.
- `there`: nothing needed.
- `differs`: it is there and not as the file says. That is told, never changed: `kernel kill` and `kernel rm` it yourself and build again, or mend the file.

A proc that is stopped or asleep stops the build: `--start` starts it, `--skip-stopped` passes it by. A goal (`goal=`) and letters (`mail=`) go only to a proc that this build started new.

# not its work

- Changes in the file to what is there already: a new model line or prompt reaches only procs started new, and only when the old `src()` folder is out of the way (move it, then build). A limits file that is missing is written, one that is there stays.
- Procs the file does not list.
- What was changed on a running agent: `build` and `read` name it, nobody puts it back.
- Keeping things running: that is the kernel. The blueprint does nothing between two calls.
- Models, keys and logins: they lie in your own llm folder and CLI config, never in the file.
- Histories, letters and memories: a tree built again starts empty.
