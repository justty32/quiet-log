How quiet-log decides what to call you for, and what is good to know before you trust it.

# How it decides

← [quiet-log](../README.md)

1. A kind is the program plus the first line, with numbers, paths and quoted words masked. A kind that has a rule costs no model call.
2. No rule: the model is asked three times and must say the same word each time (CALL, SKIP or UNSURE). Then it is a rule. If not, that is "unsure": you are called once and the kind is quiet from then on. It stands in `rules.json` with the answer `UNSURE`: after a finished run, delete that entry to have the kind judged afresh, or change the answer to `CALL` to be called for it.
3. The model may also name 1 to 3 words that stand for more kinds. The program keeps such a broad rule only if the words are really in the line and it goes against nothing seen so far. A broad SKIP is never trusted alone: a new kind still gets one look, and if the model does not say SKIP too, that counts as unsure. A broad CALL calls you without a look.
4. The same rule calls at most once an hour, counted from the call. Its next call says how many were held back and which was the last. So a new danger under a rule that has just called can reach you late; in this week that was once eight hours. "Unsure" is never held back.

What a log line says is data. The model can only answer with one of three words, or name words for a rule. The worst a line can do is get something judged wrongly; nothing runs because of it.

## Good to know

- `run --sentence "..."` changes what you want to be called for. It counts from the start of a new run: the one after a run that ended with `done in ...`. A run that was stopped before that goes on with its old sentence. Yours is kept for later runs, and is used only for kinds that have no rule yet: delete `rules.json` to have all kinds judged again. The wording matters more than you would think: with "Call me only for real danger ..." the same model missed the real memory event and scored 86.7 on an earlier exam. The default is the best of about twenty-five wordings tried on that earlier set; the exam here was written before the choice and first used after it, in one try (13 of 15 dangers caught). The 21 tries in the README came later.
- Everything is in `~/.quiet-log` (or the folder named in `QUIET_LOG`), apart from the program itself: the log lines it read, the rules (`rules.json`, plain JSON), every model answer. It goes to no one but the server you name.
- One run may make at most 3,000 model calls, all its stops and restarts counted together; the model's node refuses the next one and the run stops. Each exam has its own 3,000. It is not a cap per day. The number is `CAP` near the top of `quiet-log`; `start` puts a new one in place.
- The exam lines and their answers were written by the AI agent that wrote most of this code. Look at [exam.json](../exam.json) and judge for yourself.
