Treat an agent as a program: put one to work first, note where it fails, make it succeed more often, and only then make it cheap. This page is practice, not spec rules.

# before the project

Settle these two before you read into a project; they shape all that follows.

1. The user's attention and understanding. What costs most is what the user must read, correct or type. Know how they want to be asked and told, and keep every correction where you read it at each start, so it is made once.
2. Quota: tokens and money. Know whose account you spend, what else spends it, and who watches it. No limit named: ask once.

Then learn the project.

# steps

1. Put something to work: one agent, or a program that is there already. Let it do the real job.
2. Note each time whether it worked, and why not.
3. Raise the success rate first, in this order: change its memory or rules; give it a tool; only then add a small agent beside it.
4. When it succeeds often enough, cut the cost: what repeats, has fixed steps and needs no judgment becomes a program.
5. What needs judgment becomes a program only after a replay of old cases: where the old answer was right, the program must give the same. Leave the kinds where it differs to the agent.

Mind: a cheap agent that fails costs more than a dear one that works, since somebody has to find the failure.

# start small

At first use the sub-agents built into your CLI: nothing to set up, nothing left over. Start agents of your own in the tree when a helper must outlive your round, keep its own memory, get letters, or run on another model.
Several that belong together, or that you will set up again: write them down as one file.
See: `doc/handbook/kernel-agent.md`, `doc/handbook/blueprint.md`

# first runs

- Before a real model runs, do a dry run with fake ones. Print for each agent the whole prompt it would really get and the paths it can see, and read them yourself: a fake model does not understand the task, so it cannot show that something was left out.
- Make the first real run one round only, and read the report before you let it go on.

# does it pay

Count before you harden anything: what the work on it costs, divided by what each run then saves, is how many runs it takes to break even. If making a choice cheaper costs 5 dollars in trials and saves 1 cent a time, it pays after 500 times. A thing done rarely stays with the agent.

# find what repeats

Read the trace of what was done, not your memory of it. A program can count it without a model: which steps were slow, which failed, which files and commands come back again and again. Look after each stretch of work, and turn what comes back into a tool or a written procedure.

- See what an agent of the tree did last:
  `aos req X agent history ls -n 20`
- See what it used:
  `aos req X agent tokens`
- Save that before you take an agent away: its record goes with its folder.

Mind: for a CLI the full trace is the CLI's own conversation record; its built-in sub-agents have records of their own.
See: `doc/handbook/agent-history.md`
Spec: `spec/agent/tokens.md#/agent keeps last and total`

# a program that talks to aos

A Python program needs no wrapper of its own round `aos req`: `aos_tool.req` has `run`, `ls`, `rm` and `ask`. They return only when the thing was done; everything else raises, because no answer in time does not mean that nothing happened.

```python
import os, sys
sys.path.append(os.environ["AOS_HOME"] + "/lib")
from aos_tool import req

K = os.environ["AOS_AGENT_SELF"]        # a kernel: here yourself, with the extension kernel
try:
    print(req.ask(K + "/kernel/procs/helper", "Which files did you change?", timeout=300))
except req.Pending as e:                # it has the question and will still answer: never ask again
    print("later: aos req", K + "/kernel/procs/helper", "agent listen", e.id)
except req.Unknown as e:                # perhaps done: look before you do it again
    print("look first:", e)
except req.NotDone as e:                # nothing was done: you may do it again
    print("not asked:", e)
print(req.ls(K).keys())                 # who is under it, stopped ones too
print(req.rm(K, "helper"))              # stops it, deletes its folder; False: there was none
```

`Pending` is a kind of `Unknown`, so catch it first. For any other request: `req.run(root, "agent", "say", stdin=text)` returns what it printed.
See: the head of `lib/aos_tool/req.py`
Spec: `spec/agent/main/main.md#/Exit code tells success`

# work that comes round

What has to be done every day or hour goes into a timer, not into your conversation: there it takes room in every round, and a compaction may lose it.

- Have yourself told every day at nine:
  `aos req "$AOS_AGENT_SELF" agent timer add --name check --at 09:00 --every 1d -- $AOS_HOME/bin/aos req "$AOS_AGENT_SELF" agent say --from "$AOS_AGENT_SELF" 'look at last night' < /dev/null`
- When it needs no judgment, run the program itself; no model is called:
  `aos req "$AOS_AGENT_SELF" agent timer add --name sweep --at 09:00 --every 1d -- /abs/program < /dev/null`

See: `doc/handbook/timer.md`
Spec: `spec/agent/timer/main.md#/timer add`

# you are one too

The agent that talks to the user is the first version of the program "serve this user". When the user is not content, that is a failed run: take step 3 on yourself, first your memory or rules, then a tool, then a small agent.
