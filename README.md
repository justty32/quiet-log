A small local model reads your Linux log and calls you when a line looks serious; what it has judged becomes a plain rule.

# quiet-log

Others make agents do more. I want mine to do less and less.

quiet-log takes a week of warnings from `journalctl` and asks a model on your own machine which of them deserve your attention. A new kind of line is put to the model three times (once, if a broader rule already calls it harmless). If the answers agree, a plain rule takes that kind over and the model is not asked about it again: it stays quiet, or it calls you, at most once an hour. If the answers do not agree, you are called once, and that kind stays quiet from then on. An exam of 30 lines tells you how good the judging is.

In one real week, cut into six equal parts, the model looked at 99 events of the first part, then at 8, 28, 32, 21 and 23. So nearly all of the drop comes at once; after that it goes up and down with what is new in the log.

[The page](https://justty32.github.io/quiet-log/) shows how such a program grows in four steps, each because the person noticed something: one loop, an agent that writes rules, two teams that ask you, and back into one program. In our numbers that person is a stand-in, a small program that answers from the answer key. **[steps/README.md](steps/README.md) is the guide**: with it you take that seat yourself, on your own log, or run our lists and compare. One command for each step, every program and question included. You can hand that link to an AI agent and let it follow along. quiet-log itself, below, is an earlier and simpler program.

What does aos give here that a Python script would not? For the judging, nothing; for the rest, [see below](#what-does-aos-give-that-a-python-script-would-not).

## What you need

- Linux with `journalctl`, bash, git, and Python 3.10 or newer. No pip packages, no root.
- A local model behind an OpenAI-compatible server (LM Studio, llama.cpp, ...). Measured only with gemma 4 12B (`google/gemma-4-12b-qat`, 4-bit) in LM Studio: a download of about 7 GB, and about 10 GB of graphics memory as it was loaded here, on a 16 GB card. A smaller model or slower hardware was not tried.
- Its settings here: context length 57,344 and 4 parallel requests. quiet-log asks at most three questions at once, each of about 1,200 characters or less, so a much smaller context should do, but that was not tried. A server that takes fewer at a time lets the rest wait.
- To see the whole system's log, not only your own part, your user must be in the group `systemd-journal`, `adm` or `wheel`. If you are not, `./quiet-log run` says so. Then type `sudo journalctl -p warning --since '7 days ago' -o json > ~/week.json` and `./quiet-log run --from ~/week.json`; that file holds your log, delete it when you are done.

## Run it

```sh
git clone https://github.com/justty32/quiet-log && cd quiet-log
```

Clone it where you like. Your log and the rules do not go into the clone but into `~/.quiet-log`.

Then four lines. In LM Studio, load the model and start the server first; `curl http://localhost:1234/v1/models` lists the names. No key is needed.

```sh
proto9/install/install ~/aos/home                    # copies files into ~/aos/home, which must be new or empty
export AOS_HOME=~/aos/home
./quiet-log start --model google/gemma-4-12b-qat     # the name your server lists; other address: --url http://host:port/v1/chat/completions
./quiet-log run                                      # the last 7 days
```

What you should see:

1. `install` takes about a second. Its first line is `installed:` and the folder. The notes after it, one of them about a fake model, are for using aos by itself; quiet-log sets up its own model.
2. `start` ends with a line like `ready: the model answered SKIP in 0.1 s; tree in /home/you/.quiet-log/tree`. `start` asks the model two short questions, to see that it answers. From then on three small background programs keep running until `./quiet-log stop` or a reboot. They do not read your log; only `run` does. After a reboot, give the `export` and `start` lines again.
3. `run` prints one line for each of six batches and ends by itself. The last line here was `done in 151 s: 764 model calls for 8591 events, 382 rules, you were called 12 times (7 more were held back: the same rule had called within the hour).`

With a small log nearly every kind is new, so the model looks at almost everything and most bars are full. That is normal; the drop shows on a log of a week.

**How it calls you:** with a line in the terminal where `run` is running, and in no other way: no popup, no sound, no message. This one is from a made-up log:

```text
  CALLING YOU: 12-29 21:06 smartd: Device: /dev/sdb [SAT], 24 Currently unreadable (pending) sectors
```

The date is that of the event, so you hear of it when you run quiet-log, not when it happens. These lines are not kept in a file; `./quiet-log run | tee calls.txt` keeps them.

**What matters to you** is one sentence. As shipped it is "Ignore the small stuff. Call me for anything that may cost me data, hardware, security or the whole computer". Give your own with `./quiet-log run --sentence "..."` when you begin a new run, that is, when the last one ended with `done in ...`; later runs keep it. It is used for kinds that have no rule yet. To have all kinds judged again by it, delete `~/.quiet-log/rules.json` first. A small change of wording can make it miss real dangers, see [good to know](docs/how-it-decides.md#good-to-know).

In a second terminal (give it the `export` line too), `./quiet-log top` shows what is used while it runs: model calls now and today, how often you were called today, and how often it was right in the last exam. The 3,000 and the 12 it shows beside today's numbers are only marks; nothing is stopped there. A day there is a UTC day.

And if you like:

```sh
./quiet-log exam      # 30 public lines the rules never saw
./quiet-log rules     # the rules so far
./quiet-log stop      # closes it, deletes nothing
```

If it does not start, it says why: no server at that address, or no model of that name (it prints the names there are). `Unexpected endpoint` means that the address must end in `/v1/chat/completions`. In a new terminal, give the `export` line again.

With llama.cpp's server instead of LM Studio, give the model a name and the server a port, and use both in `start`:

```text
llama-server -hf lmstudio-community/gemma-4-12B-it-QAT-GGUF:Q4_0 --alias gemma-4-12b -np 4 -c 16384 --port 8080
./quiet-log start --model gemma-4-12b --url http://127.0.0.1:8080/v1/chat/completions
```

This was not tried here: the options are from llama.cpp's own documentation, and all numbers below are from LM Studio.

Run it again tomorrow and it goes on after the last event, with the rules it has. If it stops before `done in ...`, the same `run` line goes on with that run, its sentence and its rules. To remove everything: `./quiet-log stop`, then delete `~/.quiet-log` (your log lines and the rules), `~/aos/home` (aos) and the clone.

## What it did here

One desktop, one week.

| | |
| --- | --- |
| events | 8,591 of 215 kinds |
| model calls | 764: 186 kinds asked three times (558), 25 looked at once, and 181 questions about which words stand for a kind. The whole run took 151 seconds, with the model already loaded |
| events the model looked at | 211: 99 of 1,431 in the first batch, then 8, 28, 32, 21, and 23 of 1,432 in the last |
| times it called | 12, and 7 more held back because the same rule had called within the hour. Two were the whole computer running out of memory, both called as "unsure"; seven were systemd reporting something stopped for memory or failing to start, at least four of those from tests; one crash; two said the system had run out of file watches |
| exam | 12 to 14 of 15 dangers caught over 21 tries, mostly 13; all 15 harmless lines left quiet every time |

The same week run twice more from zero: 211 looks each time, 9 and 18 calls to me, 136 and 151 seconds. The target, set before running, was at most 12, so the third run failed it: there the model took the file watch message for serious and made a rule of it, and that message came back all day (7 calls, 99 held back). Both memory events were called right away in all three runs.

The exam score does not rise with the rules: 13, 14 and 13 of the 15 dangers in three tries before the first rule, 14, 12 and 13 after the last. The rules save work, they do not make the model better, and none of the exam lines matched a rule. In an earlier try it missed a file system that had gone read-only, and a stopped fan. Do not use it as your only alarm. The exam also asks the model alone, once per line, with no rules and no votes: 27 of 30 in each of three tries, where the whole program had 27, 28 and 28. So the votes buy little; what the program saves is work.

[The page](https://justty32.github.io/quiet-log/) (`index.html`) shows the first of these runs, event by event.

[How it decides, and what is good to know](docs/how-it-decides.md)

## Is this not just a cache?

Mostly, yes: a cache of judgements. The key is the program and the first line of the message, with numbers, paths and quoted words masked. In this week there were 215 kinds of line and the model looked 211 times, so nearly all of the saving is that, and little comes from the broader rules it writes. What you get on top: it calls you by itself, it tells you what it held back, the exam says how far to trust the model's judging (not the rules: here no exam line matched one), and the rules are one plain file, `~/.quiet-log/rules.json`. Delete an entry there (a kind that went quiet after "unsure" has one too) and the kind is judged afresh in the next run, unless a broader rule in the file covers it.

## What it is not

- Not an alarm to rely on. It misses things, see the exam above.
- Not a service. It looks when you run it.
- Not a better model. The rules save work; they do not make the judging any wiser.
- Not measured anywhere else: one computer, one week, one model.

## Similar tools

- [LogLlama](https://github.com/RysLabProjects/logllama), [LogWhisperer](https://github.com/binary-knight/logwhisperer) and [llmon](https://github.com/bigattichouse/llmon) also read Linux logs with a local model.
- Going by their READMEs, they mostly have the model summarise or explain the log each time. If that is what you want, use one of them.
- Here the model is not asked again about a kind it has judged, and there is an exam with numbers, the bad ones too.

## What does aos give that a Python script would not?

For the judging, nothing: a plain script that asks the same questions judges just as well, and for one loop you do not need aos. It is for what comes after the one loop. The idea: a model writes the program, and the program it writes calls models in turn, so the two grow together. Each time it is the person who notices something and has it changed. The doors (at the model, at the person) and the scoring are small programs of the same kind and can grow in the same way.

**In the [four steps](steps/README.md), really run**

- The person is an endpoint, like the model. "Ask me" is a letter to the person's folder, that is, a request for something scarce.
- At most four things are in front of the person at the same time. You answer one and the next comes up. Dangers go first by a fixed rule; which of the others is next, a small model picks. That picker worked in a busy test, but in the measured runs the line never got long enough to need it.
- Several agents share one model: one limit on calls at a time for all of them, calls counted for each, all of it live on one screen, `aos-top`.
- What the agents did was turned back into one aos program, which still calls the model, and a cloud model made that program cheaper: about 40% fewer calls. Not fewer letters, so it failed one of its five bars.

**Measured beside the steps, not in this folder**

- A door at the model: a small, replaceable program that decides whose call goes first. In a made-up rush, fixed rules cut the longest wait of the user's calls from 16.3 to 3.5 seconds; the calls of the rule writer waited longer. Letting the small model choose the order was tried and failed its bars.

**Built, not used in the four steps**

- [`res`](proto9/spec/proc/res/readme.md): one common way to declare anything scarce, look up who has it, take a place and report its use. `aos-top` can show it.

**Tried once**

- A model scores the results in place of the person. In three runs it found 6, 4 and 6 of 6 known mistakes, but was no better than putting the other step's question to the same lines, so it took over nothing.
- Doubt: it grows with each judgement that nobody has looked at, and at a red line a letter to the person is forced. Only played through on saved results; it does not run live.
- The door weighs how often the model is right against how busy the person is, and holds a question back when the first is high and the person is busy. Also only played through, with a made-up person.
- Scores kept for each field, to learn where a model is good. There is one small table, with too few lines to say anything yet.

**Only designed**

- The scorer is a program too, and improves in the same way as the others.

## What is underneath: aos

quiet-log is a small program on top of aos, a framework I am building in the spirit of Unix and Plan 9. Three ideas carry it:

- Every running thing is a folder. The model's node in this demo is `~/.quiet-log/tree/kernel/procs/model`.
- You ask it for something with a request: `aos req <folder> <words>`.
- A kernel shares out what is scarce. Here that is the model: at most four calls at a time (quiet-log by itself never has more than three going), and at most 3,000 in one run, stops and restarts included. That is not a cap per day.

A first example without quiet-log: an agent on your local model. `fsm-text` is a plain agent that talks to any OpenAI-compatible server, `f1` is the name you give it. Put in the model name your server lists.

```sh
export AOS_HOME=~/aos/home PATH=~/aos/home/bin:$PATH
aos-boot ~/aos/run/root
mkdir -p ~/aos/work
aos req ~/aos/run/root kernel exec --name f1 --cwd ~/aos/work "$AOS_HOME/src/fsm-text"
aos req ~/aos/run/root/kernel/procs/f1 agent llm set "$AOS_HOME/lib/llm/openai-text" --url http://127.0.0.1:1234/v1/chat/completions --model google/gemma-4-12b-qat
aos req ~/aos/run/root/kernel/procs/f1 agent ask -t 120 "Say OK in one word."
aos req ~/aos/run/root kernel ls
aos-shutdown ~/aos/run/root
```

`f1` can read any file you can read, write only under the folder given with `--cwd`, and send letters to other agents; it has no shell. The other ready agent, `eca-claude`, runs Claude Code with `--dangerously-skip-permissions`: it does not ask before it runs a command. quiet-log uses neither. Its model gets log lines and gives back words.

Words you will meet:

| Word | Means |
| --- | --- |
| root | the folder of a running thing; its address |
| request | words sent to a root: `aos req <root> <words>`; `aos help <root>` lists what it takes |
| kernel | the thing that starts others under it and shares out what they need |
| proc | one of the things under a kernel, in `kernel/procs/<name>` |
| agent | a model with a memory, tools and mail, in a root of its own |
| fsm, eca | the two kinds of agent: aos makes every model call itself (fsm), or a ready command line agent such as Claude Code does the work (eca) |

Where to read on: [what is in proto9/](proto9/README.md) (the ninth prototype, hence the name), [the handbook](proto9/install/handbook/readme.md) (one short page per thing) and [the specs](proto9/spec/readme.md).

## Who made it

The design is mine. Most of the code was written by AI, to my spec. The exam lines and their answers were written by AI too: look at [exam.json](exam.json) and judge for yourself.

## License

MIT, see [LICENSE](LICENSE).
