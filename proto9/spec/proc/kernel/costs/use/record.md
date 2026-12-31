This page defines the record a proc keeps in `use/` of what it uses, and what a kernel keeps of removed procs.

# use: the record

← [use](readme.md)

The fields and words here are those of [use](readme.md). X is a proc's root; its **kernel part** is what it tells about other procs.

## The files

`X/use/<writer>.json` is one writer's record:

```json
{"epoch": "a1", "at": "2026-12-29T08:00:00.000Z", "lines": [{"what": "tokens in", "unit": "token", "spent": 1200}]}
```

- `epoch`, `at`: as in a snapshot (aos-spec/cost/type stat.md). The writer takes a new `epoch` when a `spent` in the file starts again or falls.
- `lines`: a list of objects, each with `what` and any of `unit`, `used`, `spent`, `max`, `says`, `note`. A number not measured is `null`.
- A line has no `kernel` or `who`: the reader sets them. A line may also have `lacks` (1: its number is incomplete) and `sum: "same"`, for a shared total. `lacks` 1 is kept in the record, so an incomplete number still reads as incomplete after a stop.

The record holds totals only. It has no line per call and is not a ledger.

## Who writes which name

| Name | Writer |
|---|---|
| `self.json` | X's own program. Every program of aos writes its own, a plain kernel too |
| `below.json` | X's kernel part |
| any other `<name>.json` | anybody working for X |

A writer writes a temporary file in `use/`, whose name does not end in `.json`, and renames it over its own file. It touches no other writer's file.

A script writes `$AOS_PROC_SELF/use/<name>.json` this way; that is all it takes to be counted.

A plain agent keeps `self.json` current after each model call, so a busy or deaf agent still tells.

## below.json

Only here may a line also have `part` (`below` or `gone`; without it, `own`), `silent`, `state` and the other `sum` values; a hole line may have `what: null`.

A line keeps every field it has of these, so that a stopped kernel is answered as it last was:

| Field | Without it |
|---|---|
| `what` | the number is of nothing named |
| `unit` | numbers of different units are added |
| `used` | what is held now is not told |
| `spent` | the use leaves the sums |
| `max` | the limit is not told |
| `says` | the words are lost |
| `note` | how a slot is held is lost |
| `part` | `below` and `gone` read as `own` |
| `lacks` | an incomplete number reads as complete |
| `silent` | procs that offer nothing are not counted |
| `state` | a hole does not say why |
| `sum` | a shared or keeper's total is added again |

A kernel writes it after its children have ended on a stop, and after an answer that changed it. An answer to a question with `--what` changes only the lines it covered; the others stay.

## Reading a record

A reader trusts nothing in a record.

- A file that is not regular, is over 1 MiB or is malformed (not the JSON above, or with a key or value not allowed there) is not a record. The other files still count.
- Lines whose `what` is `cpu`, `mem` or `proc` are never believed from a record.

## What removed procs spent

A kernel K keeps it in `K/kernel/use.json`, and tells it as `gone`. When `rm --kill` or `rm --mv` removes a proc:

- **Stage**, first: write the proc's last lines to the file.
- **Delete**, next: delete or move the instance.
- **Merge**, last: merge the staged lines into `gone`.

Only lines with `spent` move, without `used`; a line with `sum` does not. Where `rm --mv` has to copy to another file system, the instance is moved once the whole copy is in place and the proc is off the list. A stage whose instance is gone counts as `gone` at once. At a start, K drops a stage whose instance is still there and merges any other. So nothing is lost and nothing counted twice.

This holds when the stage can be written. When it cannot, as on a full disk, the removal goes on, K's log says how much is lost from the sums, and the sum gets a new `epoch`.
