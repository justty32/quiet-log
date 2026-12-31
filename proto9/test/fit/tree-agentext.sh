# tree-agentext.sh: agent-bare, an agent with compact, tools-call and llm-self taken off (goal kept).
agent agent-bare
for e in compact tools-call llm-self; do aos req "$P/agent-bare" agent ext rm "$e" >/dev/null; done
must agent-bare sh -c '[ "$(aos req "$1" agent ext ls)" = goal ]' x "$P/agent-bare"
