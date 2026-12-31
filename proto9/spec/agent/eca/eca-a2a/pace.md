This file is the "many messages at once" branch of the eca-a2a extension: the CLI's inbox takes only so many messages at a time, so a round puts its messages in by portions, puts in again what the CLI dropped, and fails in finite time when the CLI takes none.

# eca-a2a: many messages at once

← [eca-a2a](readme.md)

"Put into the screen first", "Delivered", and "Blocked when it cannot put in": see [main.md](main.md). "Not put in twice": see [interrupt.md](interrupt.md). Below, X is the endpoint of an eca carrying eca-a2a.

## The CLI's inbox has a limit

A CLI may take only so many messages in a time, or hold only so many that wait, and drop the rest without a word to the sender. A round with more messages than that (an agent that had many waiting) still gets each of them in once, in order:

- The messages stay as they are: one by one, never joined into one.
- They go in by portions the inbox takes. The next portion goes in only when it is known what the CLI did with the last one, and only while few of the round's messages wait in the CLI.
- A message the CLI dropped goes in again, before those after it in the round. It counts as not put in ("Not put in twice").
- Dropped means that the CLI is known to have read it and not to have kept it. As long as that is not known, the message counts as put in and does not go in again: a message late is better than a message twice.
- The round waits for its answer until all of its messages are in and taken in. The answers of the turns between are joined as in "Getting the answer" in main.

How large a portion is, and how the adapter sees what the CLI read and kept, are up to the implementation.

## When the CLI takes nothing

Portions do not make a round wait for ever:

- T of "Delivered" counts anew from each portion put in, and only while the CLI has messages it has not taken in. The pause before the next portion does not count.
- A CLI that does not even read its inbox hangs: T then counts also while it is busy.
- An idle CLI that drops whole portions several times in a row takes no messages: delivery has failed.
- The reason then says how many of the round's messages were not taken in, and how many of these were not put in.

The messages not put in stay with the round. They go in when it runs again.
