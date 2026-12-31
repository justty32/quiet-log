The programs of aos: the code for the spec `spec/<path>` is in `lib/<the same path>`.

# proto9/lib

← [proto9](../README.md)

| Folder | What is in it |
| --- | --- |
| `base/` | Shared modules, the `aos` command (`base/cmd/`), sending and taking requests (`base/req/`) |
| `proc/` | What every running thing answers; the kernel, `aos-boot` and `aos-shutdown` (`proc/kernel/`), namespaces (`proc/ns/`), `aos-top` and `aos-ping` |
| `llm/` | Programs that call a model, and the llm kernel (`llm/kernel/`), which shares models out |
| `agent/` | An agent: rounds, tools, mail, timers, goals, compacting; `agent/eca/` drives coding CLIs |
| `webchat/` | A web chat page as a running thing |

A program finds its modules from its own real path, so it runs here as it does in `$AOS_HOME/lib`. Files and rules: [spec/impl](../spec/impl/readme.md).
