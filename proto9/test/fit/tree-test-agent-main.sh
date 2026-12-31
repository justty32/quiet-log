# tree-test-agent-main.sh: am-main, am-branch and am-llm, three plain agents for the tests of agent, and the model, tool and hook programs those tests put in.
AM_WORK=$W/am; mkdir "$AM_WORK"
AM_MODEL=$AM_WORK/model AM_TOOL=$AM_WORK/tool AM_HOOK=$AM_WORK/hook AM_FAKE=$FAKE
AM_MAIN=$P/am-main AM_BRANCH=$P/am-branch AM_LLM=$P/am-llm
export "${!AM_@}"
cat > "$AM_MODEL" <<'PY'
#!/usr/bin/env python3
# Records calls, can hold or fail the next call, and runs only fake-llm.
import json, os, sys, tempfile, time
from pathlib import Path

fake, root, *args = sys.argv[1:]
d = Path(root)
body = sys.stdin.buffer.read()
with tempfile.NamedTemporaryFile(dir=d, prefix='.call-', delete=False) as f:
    f.write(json.dumps(dict(request=json.loads(body), cwd=os.getcwd(), args=args)).encode())
    f.flush()
    os.replace(f.name, d / (Path(f.name).name[1:] + '.json'))
if (d / 'gate').exists():
    (d / 'gate').unlink()
    (d / 'entered').touch()
    end = time.monotonic() + 8
    while not (d / 'release').exists():
        if time.monotonic() >= end:
            sys.exit('fixture: model gate was not released')
        time.sleep(.02)
if (d / 'fail').exists():
    (d / 'fail').unlink()
    args.append('--fail')
with tempfile.TemporaryFile() as f:
    f.write(body)
    f.seek(0)
    os.dup2(f.fileno(), 0)
    os.execv(fake, [fake, *args])
PY
cat > "$AM_TOOL" <<'SH'
#!/bin/sh
# Defines a local tool whose runtime output shows its cwd and agent endpoint.
[ "$#" -ge 1 ] && [ "${1#/}" != "$1" ] || exit 2
seen=$1; shift
if [ "$1" = tooldef ]; then
  printf '%s\n' '{"name":"decl-test-tool","description":"Local fixture tool.","inputSchema":{"type":"object","additionalProperties":false}}'
else
  cat >/dev/null || exit 1
  printf 'ran\n' >> "$seen" || exit 1
  printf 'cwd=%s self=%s\n' "$PWD" "$AOS_AGENT_SELF"
fi
SH
cat > "$AM_HOOK" <<'SH'
#!/bin/sh
# Records hook JSON atomically, or refuses a message selected by its fixture text.
d=$1
if [ "${2:-}" = refuse ]; then
  if grep -qF 'decl-test-refused'; then echo 'fixture refused this message'; exit 1; fi
  exit 0
fi
f=$(mktemp "$d/.event-XXXXXX") || exit 1
cat > "$f" && mv "$f" "$d/$AOS_HOOK_EVENT-${f##*-}.json"
SH
chmod +x "$AM_MODEL" "$AM_TOOL" "$AM_HOOK"
plain_src "$W/src/am"
for n in am-main am-branch am-llm; do start "$n" --log log "$W/src/am"; done
for n in am-main am-branch am-llm; do up "$n" agent status; done
