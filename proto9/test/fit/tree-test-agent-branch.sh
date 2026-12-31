# tree-test-agent-branch.sh: two plain agents for the branch tests of agent: ab-agent (hook, hook-tool, park) and ab-agent2 (timeout, ext).
export AB_FAKE=$FAKE
branch_agent() {   # branch_agent NAME PREFIX: exports PREFIX_ROOT, _WORK, _SRC, _HELP; its source has a hook that notes the start
  local w=$W/$1-work h=$W/$1-work/helper s=$W/$1-work/src e x=$P/$1
  plain_src "$s" '{"ext":["compact"]}'
  echo 4 >"$s/agent/llm-timeout"
  cp "$FIT/branch-helper.py" "$h"
  mkdir -p "$s/agent/hooks/started/notify"
  printf '#!/bin/bash\n# Records the first start of the fixture.\nexec %q start %q %q\n' "$h" "$w" "$x" >"$s/agent/hooks/started/notify/ab-started"
  chmod +x "$h" "$s/agent/hooks/started/notify/ab-started"
  start "$1" --log log "$s"
  up "$1" agent status
  # added and taken off once, so that the round trips of the tests find the records they leave
  for e in 'ext add eca' 'ext rm eca' 'agent ext add tools-call' 'agent ext rm tools-call'; do must "$1" aos req "$x" $e; done
  export "$2_ROOT=$x" "$2_WORK=$w" "$2_SRC=$s" "$2_HELP=$h"
}
branch_agent ab-agent AB
branch_agent ab-agent2 AB2
