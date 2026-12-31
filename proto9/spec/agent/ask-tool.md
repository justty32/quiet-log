This file specifies the tool `ask`: an agent asks the user through attention, the user's answers are kept in a book and found again, and an answer to an authorization is never reused.

# agent: the tool ask

← [agent](readme.md)

`ask` is one tool in the install, `$AOS_HOME/tool/base/ask`, not an extension or a command. X has the ability when X has the tool; its settings are the words the tool was added with (`X agent tools get ask` prints them as `"argv"`). It calls `U attention` as `aos req` calls, where U is the user node: `AOS_USER_KERNEL`, and without it the nearest `kernel/procs/user` above the agent. U may be a door.

## Settings

```
.exec [--book /abs/file] [--owner]
```

- `--book`: the file of remembered answers, by default `X/agent/ask/answers.jsonl`. Agents given the same file share it.
- `--owner`: the tool may also `rm`, `fix` and `rule`. It is for the agent that keeps the user's answers.

## Setting up

`.exec setup X [settings]` adds the tool `ask` with these settings, takes off the tools `user_ask` and `user_notify` when X has them, and adds the hook `ask_seen` on `new_mail`. Run again it changes only what differs. It refuses when X has another tool named `ask`.

`.exec unset X` takes off the tool and the hook. It does not put back `user_ask` and `user_notify`, and it leaves `X/agent/ask/` and the book.

Exit code 0: done. 1: a call failed, and stdout names it. 2: wrong words.

## An authorization

A question is an authorization unless the caller says `reversible: true`. It is also one, whatever the caller says, when a string of the item holds one of these:

- whole words, with their common forms: `push`, `delete`, `rm`, `remove`, `erase`, `wipe`, `drop`, `send`, `upload`, `deploy`, `publish`, `release`, `pay`, `buy`, `purchase`, `authorize`, `permission`, `force`, `reset`, `overwrite`;
- anywhere, also in simplified characters: `推` (not in `推薦`, `推測`, `推論`, `推估`, `類推`), `刪`, `移除`, `清空`, `清掉`, `覆蓋`, `寄`, `送出`, `發出`, `上傳`, `發佈`, `公開`, `部署`, `付款`, `買`, `授權`, `權限`.

An answer that holds one of these makes its line an authorization too.

The word list is a net, not a proof: for everything it does not catch, the caller's `reversible: true` is trusted.

An authorization goes to the user every time. It is never answered from the book, its lines are never shown to an asker, and the tool never says that the caller may go on.

## The tool

The arguments have `op`: `ask` (default), `tell`, `ls`, `rm`, `fix`, or `rule`. Exit code 0: done, also "taken, not answered yet". 1: refused, the reason on stdout. 2: wrong arguments, or an item that is not well formed. 5: over a limit. 2 and 5 and their lines are attention's.

`ask` and `tell` first call `U attention status`. With no user node, or no attention on it, they print `not asked` with the reason, exit 1, and keep nothing. A question is not answered from the book then either.

### ask

`ask` takes `topic` (required), `item` (as in aos-spec/agent/attention), `kind`, `reversible`, `new`, `level`, `by` and `mark`. `mark` is one line of at most 200 characters that says where to go back to; it is kept as given.

A case is the topic, the kind, the title (case and runs of blanks ignored), the text (runs of blanks ignored) and each option's key, text and `then` (runs of blanks ignored). `why` and `steps` are not part of it. In order, when the question is not an authorization and `kind` is `decide` or `open`:

- The book has an answer of the user, or a rule, for this case: stdout is `[from memory n<N>, answered <time>; not an authorization]` and the answer. Nothing is queued.
- `new` is not true and the book has other answers of this topic (to `decide` or `open` questions): up to 5 are printed as `earlier n<N>: <title> -> <answer>`, then `not asked: ...`. An answer that is not the user's says whose it is.

Otherwise `U attention ask --from X` is called and its output printed. The last line says `you may go on with <key> now; the question stays with the user, and another answer means going back` for a `decide` that has `recommend` and is not an authorization. For every other question it says to wait for the answer letter.

A caller whose choice is small, can be undone and has a recommendation does it and calls `tell`, so the user reads it once; the tool's description says so.

### tell

`tell` takes `topic`, `title` and `mark`: a guess the agent made and went on with. It sends `U attention notify --level low` and keeps a line with `who` `self`. Such a line answers nothing.

### ls, rm, fix, rule

`ls` prints one line per answer: `n<N>`, topic, who, and `<title> -> <answer>`, separated by TABs; `topic` narrows it. Authorization lines are printed only by an owner's tool.

The other three need `--owner`. `rm {n}` removes an answer. `fix {n, answer}` replaces one. `rule {topic, title, answer, kind, options}` adds an answer that was given some other way. The lines of `fix` and `rule` have `who` `rule`.

## The book

A JSONL file, mode 0600, only appended to, written under the lock `<book>.lock`. One line:

```
{"n", "at", "key", "topic", "kind", "auth", "title", "options", "answer", "who", "item", "from", "cwd", "mark", "fixes"}
```

`rm` appends `{"n", "rm": m, "at"}`. For each case the last line counts; when it is removed, the case has no answer, and an older line does not come back. A line that cannot be read is skipped and stays. The book is a plain file: whoever can write it can write any line, so a line proves nothing, which is one more reason why no authorization is ever taken from it. The question's text is not kept. An answer longer than 2000 characters is not kept, and the answer it corrects is removed.

`who` is `user` when `U attention status` has no `answered by` line at the time the answer is taken in, `rule` or `self` as above, and otherwise `other: <who>`. Only `user` and `rule` answer a question.

## Taking in an answer

`X/agent/ask/open.json` holds the questions of X that may still be answered. The hook `ask_seen` on `new_mail`, and every `ask`, look at them with `U attention ls --from X --state all -j` (through a door: `listen`). An answered one adds a line. A correction adds another, with `fixes` the earlier line's number. One the butler answered waits for the user. One that was dropped, expired, withdrawn or is gone is forgotten.
