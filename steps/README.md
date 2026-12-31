The guide to the four steps of [the page](https://justty32.github.io/quiet-log/): how to run each step yourself, what you should see, and what did not work.

# The four steps

For a person, or an AI agent handed this link. Every command can be copied as it stands; none asks anything back.

A small model on your own computer reads log lines and tells you about the dangerous ones. One program does that, and it grows each time you notice something:

| Step | You notice | What changes |
| --- | --- | --- |
| 1 | nobody reads the log | one loop puts each line to the model |
| 2 | it was wrong about some lines | you say so, and a second agent writes a rule from your words |
| 3 | the rules do not help, the same dangers are still missed | two teams (sorter and judge; writer and reviewer), the last look at a rule is yours, and a door puts at most four things in front of you at once |
| 4 | it calls the model twice as often and writes to you too much | a cloud model turns the record of step 3 back into one cheaper program |

**Who is "you"?** In all numbers here and on the page it is a stand-in: a small program that answers from the answer key. On your own log it is really you.

This is not `quiet-log run`, the simpler program [in the README](../README.md).

## Before you begin

You need [what the README lists](../README.md#what-you-need): Linux, Python 3.10 or newer, and a local model behind an OpenAI-compatible server. The page's numbers are from gemma 4 12B in LM Studio; load it there and start the server. Then:

```sh
git clone https://github.com/justty32/quiet-log && cd quiet-log
proto9/install/install ~/aos/home   # its note about a fake model does not matter
export AOS_HOME=~/aos/home
```

Every new terminal needs the `export` line again. The steps write only into `~/.quiet-log/steps`, and each run closes the tree of the run before and begins a new one.

## Two ways to run each step

- **On the lists**, to compare with the page. Nobody has to answer: the stand-in reads one letter at a time and answers after 2 seconds.
- **On your own log**, with `--own`, for example `steps/run 3 --own`. The letters are for you, and what you say goes to the agent that writes the rules. Step by step: [own-log.md](own-log.md).

The lists are invented lines, in [lists/](lists/) and [../exam.json](../exam.json): 30 **practice** lines; the **exam**, 30 lines, 15 of them dangers; **exam2**, 30 others; **small**, 240 harmless everyday events.

**Not the same as on the page:** its numbers for the real week and the "240 small events" come from a real log, which is private and not included. `small.json` is invented. Compare only the exams.

**Time:** the four runs took 1.8, 2.3, 3.2 and 2.2 minutes here. On a slower computer add `--on exam`: only the practice lines and the exam.

## Step 1: one loop

You want to hear of dangers without reading the log yourself. So a loop asks the model about each line: CALL, SKIP or UNSURE. Anything but SKIP becomes a letter to you.

```sh
steps/run 1 --model google/gemma-4-12b-qat
```

`--model` is the name your server lists. Without `--url http://host:port/v1/chat/completions` it looks for LM Studio on this computer. Later runs remember both. You should see this table, then the page's numbers and the lines it got wrong:

```text
list      dangers told  false alarms  letters  model calls
exam          12 of 15       0 of 15       12           30
exam2         13 of 15       1 of 15       14           30
small           0 of 0      0 of 240        0          240
```

**Compare:** the exam on the page is 12, 12, 12 of 15 and no false alarm. One more or less is normal. The page has no exam2 for steps 1 and 2. **What did not work:** it misses the same few dangers in each run; they are listed under the table.

**To watch it**, in a second terminal while a step runs:

```bash
steps/run top
```

It opens `aos-top`: the bars show how much of the model is taken, the rows who uses it. Purple is you, cyan are agents and models. `q` closes it.

## Step 2: an agent writes rules

Step 1 was silent about some dangers. You do not mend the program yourself: you say "that was wrong", and an agent, the writer, makes a small Python rule from it. That happens on the 30 practice lines. A rule goes live only if it gets all of them right; from then on it is looked at before the model.

```sh
steps/run 2
```

```text
  2 corrections, 2 rules live, 60 model calls
list      dangers told  false alarms  letters  model calls
exam          12 of 15       0 of 15       12           30
exam2         13 of 15       1 of 15       14           29
small           0 of 0      0 of 240        0          240
```

**Compare:** 12, 13, 12 of 15, no false alarm; on the page 2 or 3 rules written a run and 6 of 7 live. **What did not work:** the rules. They are right but so narrow that they hardly ever fire. Here one did, once (exam2). Next to nothing is saved, nothing gets better.

## Step 3: two teams, and they ask you

The rules of step 2 changed next to nothing, and the same dangers are missed. One agent for each job is not enough, and you want a say before a rule goes live. So the sorter puts a line into an area (memory, disk, security ...), the judge gets the hint for that area with it. A reviewer reads each rule, and you have the last look. Before you stands the door: at most four things at once, dangers first, the same complaint joined.

```sh
steps/run 3
```

```text
list      dangers told  false alarms  letters  model calls
exam          15 of 15       0 of 15       15           60
exam2         15 of 15       1 of 15       16           60
small           0 of 0      2 of 240        2          480
exam: most open at once 4, longest wait of a danger 20.7 s
```

**Compare:** 15, 14, 14 of 15, no false alarm, 60 model calls; the longest wait of a danger 21.9, 20.1, 18.0 seconds; exam2 once, 15 of 15 and 1 false alarm. In `top`, "open now" is what lies before you; it does not go above 4. **What did not work:** it is noisy on a real log, which you cannot see here. On the 240 real small events it wrote 48, 48 and 46 letters where step 2 wrote 4, 3 and 6; our invented ones are easier. And it needs twice the calls.

## Step 4: back into one program

Step 3 finds the dangers, but it needs two calls for each line, and on a real log it writes to you far too often. So a cloud model read the record of what the agents did and made one program of it: [step4/watcher.py](step4/watcher.py) does the work of all of them. It does not ask again about the same line within a day, nor sort a sentence it has sorted before.

```sh
steps/run 4
```

```text
list      dangers told  false alarms  letters  model calls
exam          15 of 15       0 of 15       15           60
exam2         15 of 15       1 of 15       16           60
small           0 of 0      2 of 240        2          184
```

**Compare:** 15, 14, 15 of 15, no false alarm; 143 model calls for the small events where step 3 made 480 (195 when they come right after the practice lines, as here). **What did not work:** it did not write fewer letters. That was one of five bars we had set beforehand, so by our own rule it does not replace step 3.

**To make this program yourself** with your own cloud AI from your own step 3, read [step4/README.md](step4/README.md).

## Where to look

| To see | Look in |
| --- | --- |
| every question the agents ask the model, and the form of a rule | [prompts.py](prompts.py) |
| who does what in steps 1 to 3 | [story.py](story.py), [writing.py](writing.py) |
| what a rule may do; the door before you | [rules.py](rules.py); [butler.py](butler.py) |
| what runs and checks step 4; how the tree is set up | [step4.py](step4.py), [replay.py](replay.py); [base.py](base.py) |
| the numbers of your last run | `~/.quiet-log/steps/result-1.json` to `result-4.json` |

Ctrl-C ends a run; the same line starts it anew. At the end, `steps/run stop` closes the tree; to remove everything, delete `~/.quiet-log/steps`.

**What aos does here:** a plain Python script that asks the same questions would judge just as well; what aos adds is in [the README](../README.md#what-does-aos-give-that-a-python-script-would-not).
