This file is the "compact_idle" branch of the compact extension's implementation: the shipped hook that has an idle agent save its notes and compacts it before its prompt cache is lost.

# compact: compact_idle

← [compact](readme.md)

Nothing in this file is required by the spec. Hooks: see aos-spec/agent; timer: see aos-spec/agent/timer. Below, X is the endpoint of an agent.

An agent idle for almost as long as the prompt cache lives saves its notes and is compacted while the cache is still warm. The next wake then reads a short conversation, not a long one at full price.

On, and off:

```
X agent hook done add --name compact-idle -- $AOS_HOME/lib/agent/compact/compact_idle
X agent hook done rm compact-idle
```

- Event: `done`. Each `done` sets one timer on X, named `compact-idle`, for the idle time. A new round before then moves the timer.
- When it runs, X gets one message (`say --queue`) that asks it to write down in its own notes what is in no file yet. The `done` of that round, when it answered this message alone and nothing else waits, sets no new clock: 1 s later `X agent compact` is called. Nobody woke X since, so it is asked and compacted once, until the next real `done`.
- A message in between (it joins the round, waits, or comes in the 1 s after): the compact is dropped, and that message's `done` sets the clock anew. One that comes once the compact has begun is answered after it.
- It works the same for an eca whose CLI compacts by itself: `X agent compact` asks the CLI.
- `--no-save` after the program's name: no save round, only the compact (an agent with no notes, such as `eca-translator`).

The settings are files in `X/agent/`, read each time:

| File | What | Without it |
|---|---|---|
| `compact_idle` | The idle time, a timer duration (`3000`, `50m`) | `50m` |
| `compact_idle_thres` | Below so many tokens of context (`ctx` of the last call, else `in`) nothing is done | 50000 |
| `compact_idle_last_say` | The message; `{idle}` in it becomes the idle time | A short English one: save where you are, start nothing new, send no letters |

- Why 50 minutes: Claude Code's cache lives 1 hour after its last use. At 1 hour it is just gone, and the compact itself reads everything at full price. 10 minutes are left for the save round to begin. With a 5-minute cache: `4m`.
- Why 50000: in input-token prices (cache read 0.1, 1-hour cache write 2, output 5), saving and compacting cost about 0.3 of the context plus 17000, and the next wake 37000 instead of twice the context: even at about 49000. Tried with 163000 tokens (Claude Code, haiku): 103000 in place of 298000.
- It pays only if X is woken after the cache is gone. At 163000 tokens an agent never woken again costs 65000 for nothing, so it pays when at least one in four is woken; nearer to 50000, only when nearly all are.

It does nothing, and sets no new clock, when:

- it runs later than planned by over a tenth of the idle time (5 s at least): the machine slept, or X was down. The timer makes the missed run up, but the cache may be gone;
- the hook was taken off meanwhile;
- X is not idle (paused, parked, a round running), or its CLI stays with work of its own;
- the screen is open, whether someone types or not: a person may be in the middle of a line, and Claude Code cannot be asked to compact there;
- X starts a new conversation every round, or its size is not known.

What it did last, and why not, is `"last"` in `X/agent/compact_idle.json`, with the time in `"at"`. While `X/agent/` still has a file of an old name (`compact_idle_at`, `compact_idle_say`: not read), `"warning"` there says what to rename it to.

Not covered: a save round that waits long for a slot of an eca kernel runs with a cold cache.
