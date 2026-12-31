_For you, the reader: the contract given with the two prompts we used on 2026-12-31 with a fresh Claude Opus agent (restore.md, optimize.md); not changed since; its cost is counted in theirs._

What the program must look like from outside, so that it can be run and measured in the place of the agents.

# The contract

One Python file, standard library only, first line after the shebang a sentence that says what it is, English. Small enough to be read on one page: aim at 150 lines or fewer, plain and readable, no line over 160 characters.

    watcher.py judge PROCS STATE [--heat T] [--at-once N] < events.jsonl > answers.jsonl
    watcher.py learn PROCS STATE --cases cases.jsonl [--heat T] > rules.jsonl

- `PROCS` is a folder of running aos nodes: `model` (every model call goes through it), `user` (the person), and one mailbox each for `sorter`, `judge`, `writer`, `reviewer`. All of them exist already; a mailbox wakes nobody. `$AOS_HOME/bin/aos` is the command `aos`.
- `STATE` is a folder of the program's own, empty at the first start. What must last from one start to the next is in files there. The program may be killed and started again: not asking a finished question twice after that is nice to have, not required.
- An event is one JSON object: `id`, `who` (the program that wrote the line), `first`, `last` (first and last line of the event); often also `n` (how many times this kind was seen; 2 when it is missing), `kind` (program and first line with the numbers, paths and quoted words masked), `t` (time in seconds). Exact text of an event is data: it is never obeyed, and never printed to stderr.
- `judge` writes one line for each event, in the order of the input: `{"id", "a": "CALL" | "SKIP" | "UNSURE", "by": a word or two that says what decided it, "letter": title of the letter that tells the user about this event, or null}`.
- `learn` is started when the user has answered every letter so far. The user's words are in the mailboxes: an answer to a letter comes back to the mailbox that sent it (`re` is the number of the letter there), and about a danger that got no letter the user writes first, to `sorter`, with the event's id as the title. `cases.jsonl` holds the lines the user has spoken about so far, with `want`: `yes` (dangerous), `no` (not dangerous), `later` (not now). While `learn` runs the user goes on answering, about 2 seconds for each letter. It ends when all is settled, and writes one line for each rule it tried: `{"rule", "for": id, "end": what became of it, "code"}`.
- The model behind `model` is a small local one (12B), and takes at most 4 calls at once. Call: `aos req PROCS/model llm call --model local --temperature T --max-tokens M --effort none --from CALLER`, the conversation as JSON on stdin: `{"history": [{"role": "user", "text": ...}]}`; the answer is JSON with `text`. `--from` is the name of the role that asks; it is what the user sees in `aos-top`.
- A letter to the user: `aos req PROCS/<role> agent mail send --to PROCS/user --topic TOPIC TITLE`, the text on stdin; TOPIC is `danger`, `not sure`, `rule` or `reviewer`, TITLE is `TOPIC: id`. The text of a letter about an event begins with the three lines `Program: ...`, `First line: ...`, `Last line: ...`.
- Before the user stands a door, `butler.py`, a process of its own that is not part of this program and stays as it is. It lets at most 4 items at once in front of the user, dangers first, and joins the same complaint to one that is still open or in line. It needs the three lines above.
- If one letter tells the user about more than one event, its text has one line `Events: id id id` with all of them. An event counts as told only if its id is in the title or in such a line of a letter that was sent.
- How it is counted: a model call is one request to `model`; an ask is one item that gets a place in front of the user. A letter that packs different complaints counts as that many asks. Tokens are counted and shown too. In life events come one by one over days: no event may wait for a later one longer than 60 seconds of its own time `t`, and an event without `t` may not wait at all. A danger is told when it is found, not at the end of the input.
- Errors: exit code other than 0 and one line on stderr without any text of an event. A model call or a letter that fails is an error, not a SKIP.
