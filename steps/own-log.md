How to run the four steps on your own log: what the program does, how you answer it, and a whole example.

# The steps on your own log

First do [what the guide says before you begin](README.md#before-you-begin). Then:

```bash
steps/run 3 --own              # or 1, 2, 4; --days 7 is the default; --from FILE reads a saved `journalctl -o json`
```

It takes the first event of each kind from your journal, the same warnings that `quiet-log` reads, and asks the model about each. Step 1 ends at once. In the other steps the program then waits for you, as long as you like. You answer in a second terminal (give it the `export AOS_HOME=~/aos/home` line first):

```bash
steps/you                                  # what is in front of you, each with its ID, and how many wait in line
steps/you ID "not dangerous"               # or: dangerous, or: not now; more words may follow
steps/you quiet                            # what it did not tell you about
steps/you missed ID                        # that one was a danger, you were quiet
steps/you done                             # go on with what I have answered
```

Nothing here asks back or waits, so a program can use it too.

## An example

From step 4 on a small made-up log. `steps/you` shows:

```text
[u1] danger: od69d30    from the watcher
    Program: kernel
    First line: EXT4-fs error (device sdb1): ext4_find_entry:1683: inode #131074: comm backup: reading directory lblock 0
    Last line: EXT4-fs error (device sdb1): ext4_find_entry:1683: inode #131074: comm backup: reading directory lblock 0
    answer with: steps/you u1 dangerous | "not dangerous" | "not now"

[u3] danger: odb0d55    from the watcher
    Program: smartd
    First line: Device: /dev/sdb [SAT], 24 Currently unreadable (pending) sectors
    Last line: Device: /dev/sdb [SAT], 24 Currently unreadable (pending) sectors
    answer with: steps/you u3 dangerous | "not dangerous" | "not now"

2 in front of you
When you have answered what you want: steps/you done      What it stayed quiet about: steps/you quiet
```

An answer: `steps/you u3 "not dangerous, sdb is an old stick I only test with"`, then `steps/you done`. What you call wrong goes to the writer, and its rule comes back to you as a question (not in step 2, where it goes live at once, and in step 4 not for a rule that only calls):

```text
[u4] rule: r1.2    from the writer of rules
    A new rule, because you said "not dangerous, sdb is an old stick I only test with" about this event:
    Program: smartd
    First line: Device: /dev/sdb [SAT], 24 Currently unreadable (pending) sectors
    Last line: Device: /dev/sdb [SAT], 24 Currently unreadable (pending) sectors

    def rule(who, first, last):
        if who == "smartd" and "/dev/sdb" in first and "unreadable (pending) sectors" in first:
            return "SKIP"
        return None

    It gets all practice lines right. May it be used? It is used only if the answer begins with yes.
    answer with: steps/you u4 yes | no
```

`steps/you u4 yes` lets it in, `no` does not. A second run of step 4 on the same log then says `12 events, 11 remembered, 0 model calls`.

## Good to know

- **How long:** 240 events (a week of our real log had 215 kinds) took step 3 less than a minute here; your answers take the rest. How good it is on your log, only your answers can tell.
- The steps read the log once and end. They show how such a program grows; for every day there is [quiet-log itself](../README.md).
- **Few rules get as far as you.** All practice lines must stay right, and a rule that breaks one is dropped. The run prints every rule and why it was dropped; "refused" means that the writer used something [rules.py](rules.py) does not allow.
- **The reviewer does not decide, you do.** In steps 3 and 4 it looks for a line that the rule gets wrong. The first time it finds one, the writer tries again. If it is against the second try too, that rule comes to you all the same, with "The reviewer thinks it is wrong for: ..." in the letter. It is strict and sometimes wrong itself: it has named the very event we had just answered. On our lists this is different: there the reviewer's no is final, and that is how the numbers on the page were measured.
- Rules you let in are kept for your next run of steps 2 and 3. Step 4 keeps its own memory, as long as you run nothing else in between.
- "Not now" counts as "do not tell me" for lines like this one. In step 4, a line you have waved off stays quiet when the same text comes again: "not now" for a day, "not dangerous" until it comes about ten times as often.
- A new run begins with a new tree. If letters of your own log still wait for an answer, it does not start: answer them, or give `--drop` to throw them away.
- Your log lines go to your model server and into `~/.quiet-log/steps`, nowhere else.

**For an AI agent that follows this for somebody:** the answers are the person's, not yours. Show them what `steps/you` prints and pass on their words.
