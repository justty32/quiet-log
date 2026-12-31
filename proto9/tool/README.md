Tools: the base set an agent may call, and tools for people.

# proto9/tool

← [proto9](../README.md)

| Folder | What is in it |
| --- | --- |
| `base/` | One folder per tool an agent may call: read, list and write files, read a part of a JSON or Markdown file, mail, the time, and more. Each has a `tooldef.json` ([spec](../spec/llm/tooldef/readme.md)) |
| `lib/` | The modules those tools share |
| `p9ft/` | `aos-mount`: a tree of running things as one mounted, read-friendly view |
| `peer/` | Carries letters between two computers through a private git repo |
| `blueprint/` | `aos-blueprint`: write a whole tree as one short Python file, then show, build or remove it |
