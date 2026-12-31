This file is the spec for the resource kernel, a subdomain of proc: a proc that knows how much there is of something scarce, gives places of it in turn, and shows who uses it.

# res: resource kernel spec

← [proc](../readme.md)

A resource kernel is a proc that keeps one or more resources: anything there is not enough of, such as calls to a model, a screen, or a person's attention. Four actions cover them: declare a resource and how much there is of it, look at what is used, ask for a place and hold it, and report how a place is used. One open request is one place: it is given back when that request is gone, whatever the reason. Callers wait in line, first come, first served.

Any proc whose thing is scarce can start one beside it or under it. Whoever asks need not be a proc: a name is enough.

Read this to put a limit on something shared, to take a place of it, or to show or decide who gets it.

## Why

Whoever owns something scarce needs the same four actions, and whoever uses or shows it should learn them once. This spec gives them one form, so a new resource needs a declaration and no new program.

It is only the count and the line. It does not know what a resource is, and does not stop anyone who uses it without asking.

## Contents

| Group | Name | What it is |
|---|---|---|
| Main | [main.md](main.md) | Role (where K accepts requests, names and numbers), declaring (`set`, `rm`, `hold`, `go`), places (`take`, whose turn it is, `tell`), deciding who goes first (`move-to`, `drop`), looking (`ls`, `queue`, `status`, `now.json`, readings), stop and start again, what K does not do, holding a place while a command runs, exit codes |
| Declaration | [decl.json](decl.json) | Read-only checks of a resource kernel (a proc): status, its ext, the two spellings, the forms of `ls`, `queue` and `now.json`, wrong calls exit 2 and unknown numbers 1 with nothing changed. The probe is `res status`; `_note` names the heading each check is for. Calls that declare, take, tell, drop or move are not asked |

Runnable files: none. The implementation is outside this folder: `res`, `res-run` and their modules in `proto9/lib/proc/res`, the source folder `proto9/src/res`.
