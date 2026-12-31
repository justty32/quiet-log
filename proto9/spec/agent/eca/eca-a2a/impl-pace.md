This file is the "many messages at once" part of eca-a2a's implementation: the limits of Claude Code's inbox, the portions, and the two signs that tell a dropped message from one that waits.

# eca-a2a: implementation of the portions

← [eca-a2a](readme.md)

Nothing in this file is required by the spec ([pace.md](pace.md)). In the source: `ecaa2apace.py`.

## What Claude Code's inbox takes

Seen with 2.1.358: from one sending process 30 messages at once, then about one every 2 seconds, whatever sender names they carry; its documentation says that at most 50 wait, whoever sent them. It drops the others and tells the sender nothing. The numbers can change without a new version, so the adapter stays below them and also looks at what became of each message.

## The portions

- At most 25 messages at once, saved up at one every 2 seconds, and at most 45 of the round's waiting in the CLI. 232 messages take about 7 minutes.
- After a drop: 20 seconds without a portion, and the saving starts from nothing.
- An idle CLI that dropped three portions in a row whole: failed.

## What became of a message

- Read: Claude Code ends the connection only when it has read all of it. If it did not within a second, an empty connection asks again after 5 seconds, then every 20 seconds.
- Kept: Claude Code writes each message it queues into its conversation file at once, with the receipt id, also in the middle of a turn or behind an open menu. The `start` line has that file's path (`"conv"`, from the hook's `transcript_path`). The format of that file is not documented.
- Read, and 5 seconds later neither in that file nor with a receipt: dropped. Its entry leaves `X/eca/a2a/put`.
- No path, or a file that cannot be read: not known, so nothing goes in again, and the next portion waits for the receipts.

The entries of `X/eca/a2a/put` also have `"conv"` and `"pos"`: the conversation file and its size just before the portion went in. A later try looks from there on.
