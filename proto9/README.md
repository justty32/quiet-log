aos, the ninth prototype: the specs, the programs written to them, and the installer.

# proto9

← [quiet-log](../README.md)

| Folder | What is in it |
| --- | --- |
| [spec/](spec/readme.md) | The specs. Start at "How to read" |
| [install/](install/README.md) | The installer, how to start and stop, how to connect a model, and the [handbook](install/handbook/readme.md): one short page per thing |
| [lib/](lib/README.md) | The programs |
| [src/](src/) | Ready-made folders a kernel can start: `fsm-text` (an agent on any OpenAI-compatible server), `eca-claude` (an agent on Claude Code; it starts it with `--dangerously-skip-permissions`, read [the FAQ](install/docs/03-update-and-faq.md) first), `llm` (shares out models), `kernel`, `human` and a few more |
| [tool/](tool/README.md) | The base tools an agent may call, and tools for people |
| [test/](test/README.md) | The tests; `test/run` runs them |
| `example/tool/` | Three toy tools the installer copies as examples |

Python's standard library only; no packages to install. Some comments in the code are still in Chinese, and the longer notes on the programs are not here because they are too.
