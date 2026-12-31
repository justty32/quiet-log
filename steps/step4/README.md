How to turn your own step 3 into one program with a cloud AI, how to check the result, and what came out when we did it.

# Step 4 by yourself

You need [step 3](../README.md#step-3-two-teams-and-they-ask-you) run once on the lists, and an AI agent that can read and write files (we used Claude Opus in Claude Code). `steps/run 3` leaves all that the agent needs in one folder, `~/.quiet-log/steps/record`: the record of what each agent asked, was told and did on the 30 practice lines (`trace.json`), the code, the contract the new program has to keep, some pages of the aos manual, and the two prompts. Nothing of your own log is in it. A later `steps/run 3` on the lists writes a new one; a folder in which an agent has left a program is renamed first, not deleted.

1. **Restore.** Start a new agent in that folder and tell it: `Read restore.md and do what it says.` It writes `restored/watcher.py`, one program that does the same as the agents. For us: 6 minutes, 134,157 tokens.
2. **Check it against the record.** This needs no model: the answers in the record are played back.

```bash
steps/run check --program ~/.quiet-log/steps/record/restored/watcher.py
```

3. **Optimize.** Start another new agent in the same folder: `Read optimize.md and do what it says.` It writes `optimized/watcher.py` and `list.md`, what it left out and why. For us: 11 minutes, 162,666 tokens. Check it in the same way. If you are not content, tell that agent what the check and the run printed; the prompt allows three rounds.
4. **Run it on the model**, and compare with step 3 and with ours:

```bash
steps/run 4 --program ~/.quiet-log/steps/record/optimized/watcher.py
```

Our program is checked in the same way, with no `--program`. It should show fewer calls and the same decisions:

```sh
steps/run check
```

```text
                          record  program
model calls                  120       62
  by judge                    59       30
  by reviewer                  1        1
  by sorter                   59       30
  by writer                    1        1
letters                       30       15
questions not in the record: 0; the same questions in the same order: no
decisions: practice: 30 of 30 the same; practice again: 30 of 30 the same
rule: the same
...
result: the same decisions with 62 model calls in place of 120, and no question the record does not have. This is what an optimized program should show.
```

The letters are half as many because the practice lines come twice in the record, and the program neither writes again about a line you have answered nor asks you about a rule that only calls.

**How to read it.** A restored program should show no difference at all. An optimized one makes fewer calls, may ask nothing that the record does not hold, and decides the same. A question that is not in the record gets no answer, so a program with new questions can only be tried on the model.

**Before you believe a saving**, write down what must hold, as we did in [optimize.md](optimize.md), and do not change it afterwards.

## Our result

- [watcher.py](watcher.py) is the optimized program, [list.md](list.md) what it leaves out. Tell your agent not to open them before it is done; the prompts say so too.
- Whole runs on the model: 1,090 calls became 643. Restored against step 3: 3 of 485 decisions differed.
- Failed: the bar "fewer things in front of the person, on every list". Exam 15, 14, 15 against 15, 14, 14.
- A second round, to bring the letters down, failed too: 40% fewer letters, but by joining them, not by better judging. It is not included.

The prompts: [restore.md](restore.md), [optimize.md](optimize.md); the contract: [contract.md](contract.md).
