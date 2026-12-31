aos: a strange, Unix-minded OS framework for the age of AI agents. This is its handbook: one short page per thing, in the manner of tldr. Every answer ends in the spec rule behind it.

# how

- See what X is:
  `aos help X`
- See the parts of a page (`json_ls`, `json_get`: tools, not commands):
  `json_ls $AOS_HOME/doc/handbook/mail.md`
- See every task of a part, with depth 2:
  `json_ls $AOS_HOME/doc/handbook/mail.md#/req`
- Get one answer:
  `json_get $AOS_HOME/doc/handbook/mail.md#/req/mail send`
- The same in a shell:
  `echo '{"path": "$AOS_HOME/doc/handbook/mail.md"}' | aos exec $AOS_HOME/tool/base/json_ls`
- Search all pages:
  `grep -rni timer $AOS_HOME/doc/handbook`

A word that `aos help X` lists under `# aos req X` as a domain (`agent`, `kernel`, `llm`, `webchat`...) is a page here. Only `# aos exec X` means X is a source or a tool. Every page can be read whole.

# parts

- what: what the thing is.
- req: lines that ask a running thing to do something (`aos req`). A heading is the words you type.
- exec: lines you run yourself, on a folder or with your own terminal (`aos exec`).
- works: how it works inside, a few steps in the order they happen.

`req` and `exec` are the two groups `aos help X` prints. Starting a thing is a request to a kernel whose word is `exec`: page kernel, part `req`.

# read

- paths: a pointer starts at `$AOS_HOME`. `spec/...md#/<heading>` is one spec rule, and `json_get` takes it as it is. How the specs are laid out is in `spec/readme.md#/How to read`
- X: the root of the thing you aim at. Yourself is `$AOS_AGENT_SELF`. The kernel over you is `$AOS_KERNEL`. Other capitals (K, S, R, L, W...) are said in the first line of their page.
- flags: a line is one way that works. For all flags write `help` where `req` or `exec` is. If `help` answers `unknown call`, X runs older code and the usage is in the error. `spec/base/call-help.md#/help`
- no shell: `what` and `works` are all yours. A `req` or `exec` line you cannot send, so mail it to an agent that has a shell.
- the spec wins: where a line here and a spec differ, the spec is right.

# things

Each is the page `doc/handbook/<name>.md`.

- agent: a running agent, you or another. Talk to it, pause and cancel, compacting, goals, its model and tools.
- agent-history: what an agent said and did: list, change, clear.
- mail: letters between agents. Send, read, answer.
- timer: run a program for an agent later or again and again.
- hook: run a program when something happens; the events.
- eca: an agent with a CLI screen. Open, close, look; what the CLI does itself.
- eca-kernel: the slots for coding CLIs on one computer. Who holds, who waits, the limits.
- res: places of anything scarce, given in turn. Ask, hold, look.
- wca: an agent whose model is a web chat.
- attention: the queue in front of the user. Ask the user, tell the user, get the answer.
- kernel: what starts things and keeps them. Start, kill, list, sleep, wake; find an agent's root.
- kernel-agent: start an agent under you or next to you, give it work, stop it.
- blueprint: several running things in one file: build them, build them again, read them back, take them away.
- shut-in: you run in a namespace: what you can and cannot do from inside, what to ask for.
- on-windows: what to type instead when the computer runs Windows, and what is missing there.
- agent-as-program: how to build with agents: first make it work, then make it cheap.
- proc: any running thing. Stop, state, log, ns, `src merge`.
- llm: an llm kernel. Its models, one call, use, the queue.
- webchat: a web chat page as a running thing. Send, conversations, limits.
- source: a folder a kernel starts from. See its defaults, make your own.
- decl: how a spec folder says what X must do, and how you check it.
- tool: a tool an agent may call. What it takes, the shipped ones (`start`, `ask`), giving one.
- home: what is installed. The `aos` command, the folders, the three env names, which version.
- pictures: a diagram or status picture as text (ASCII, box lines, SVG, HTML); when and how to ask for a generated image.
