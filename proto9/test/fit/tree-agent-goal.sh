# tree-agent-goal.sh: agent-goal (a goal set; it starts no round) and agent-nogoal (goal taken off).
agent agent-goal
aos req "$P/agent-goal" agent goal set -n 2 -m 5 finish the decl report >/dev/null
wait_for 10 sh -c '[ "$(aos req "$1" agent status)" = idle ]' x "$P/agent-goal"
must agent-goal sh -c 'aos req "$1" agent goal | grep -qF "finish the decl report"' x "$P/agent-goal"
agent agent-nogoal
must agent-nogoal aos req "$P/agent-nogoal" agent ext rm goal
