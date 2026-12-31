# tree-agent-branch.sh: source, the fsm-text source folder (it fits no spec), and that the core agent has what the agent branch pages may skip.
obj source "$H/src/fsm-text"
must source test -f "$H/src/fsm-text/agent/system.md"
must agent sh -c 'aos exec "$1" agent tools ls | grep -q . && aos exec "$1" agent hook ls | grep -q .' x "$H/src/fsm-text"
