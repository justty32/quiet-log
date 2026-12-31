# tree-test-kernel-b.sh: kb-carrier, an agent that carries the kernel domain from its source and has a tool that prints the AOS_KERNEL it was given.
s=$W/src/kb; cp -r "$H/src/fsm-text" "$s"; chmod -R u+w "$s"
python3 - "$s/meta.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d['ext'].append('kernel'); json.dump(d, open(sys.argv[1], 'w'))
PY
echo '$AOS_HOME/lib/llm/fake-llm' >"$s/agent/llm"
cat >"$s/agent/tools/decl-test-kernel-env" <<'SH'
#!/bin/sh
# Prints only the kernel endpoint that the agent gave this fixture tool.
if [ "$1" = tooldef ]; then
  echo '{"name":"decl-test-kernel-env","description":"Report the fixture kernel endpoint.","inputSchema":{"type":"object"}}'
else
  printf '%s\n' "${AOS_KERNEL-}"
fi
SH
chmod +x "$s/agent/tools/decl-test-kernel-env"
start kb-carrier --log log "$s"
up kb-carrier agent status
up kb-carrier kernel ls
export KB_PARENT=$R KB_CARRIER=$P/kb-carrier
