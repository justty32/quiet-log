#!/usr/bin/env bash
# guard.sh: the eca guard: which rm it stops, what the usage ledger keeps out, that every CLI starts with the guard or not at all, and that cut names stay apart (no tree).
. "$(dirname "$(realpath "$0")")/lib.sh"
ECA=$H/lib/agent/eca

# ---- the hook judges commands; none is run ----
begin rm-out-of-scratch
X=$W/x; S=$W/scratch; REPO=$W/me/repo/proj; CONF=$X/eca/guard/conf.json
mkdir -p "$X/eca/guard" "$S" "$REPO"
echo block >"$X/eca/guard/mode"
ln -s "$REPO" "$S/l"
printf '{"scratch": ["%s/", "/tmp/", "$TMPDIR/"], "repos": ["%s/me/repo/"]}\n' "$S" "$W" >"$CONF"
verdict() {   # verdict TMPDIR-or-- COMMAND: deny | allow
  local out td=(-u TMPDIR); [ "$1" = -- ] || td=("TMPDIR=$1")
  out=$(CMD=$2 CWD=$S py -c 'import json, os
print(json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": os.environ["CWD"], "tool_input": {"command": os.environ["CMD"]}}))' |
    env "${td[@]}" HOME="$W/me" "$ECA/guard/eca-guard-hook" "$X" 2>&1) || { echo "exit $?: $out"; return; }
  case "$out" in *'"deny"'*) echo deny;; '') echo allow;; *) echo "other: $out";; esac
}
eq unset-glob   deny  "$(verdict -- 'rm -rf $TMPDIR/*')"
eq unset-dotdot deny  "$(verdict -- 'rm -rf "$TMPDIR"/../me/repo')"
eq unset-braced deny  "$(verdict -- 'rm -rf ${TMPDIR}/x')"
eq link-slash   deny  "$(verdict "$S" "rm -rf $S/l/")"
eq link-glob    deny  "$(verdict "$S" "rm -rf $S/l/*")"
eq set-ok       allow "$(verdict "$S" 'rm -rf $TMPDIR/x')"
eq link-itself  allow "$(verdict "$S" "rm -rf $S/l")"
# a conf that cannot be used: every rule is on, also the one it turns off
printf '{"rules": {"no-bare-ls": false}}\n' >"$CONF"
eq rule-off     allow "$(verdict -- 'echo $(ls)')"
printf '{"rules": ["no-bare-ls"]}\n' >"$CONF"
eq bad-shape    deny  "$(verdict -- 'echo $(ls)')"
rm "$CONF"; mkfifo "$CONF"
eq fifo-conf    deny  "$(verdict -- 'echo $(ls)')"

begin ledger-masks-keys
mkdir -p "$W/u"
got=$(PYTHONPATH=$H/lib/base:$ECA py - "$W/u" <<'PY'
import json, os, sys
sys.dont_write_bytecode = True
import aos_path  # noqa: F401
import ecallmusage as U
root = sys.argv[1]
U.keep_usage(root, {'usage': {'input_tokens': 1}, 'result': 'the answer', 'num_turns': 1, 'permission_denials': [
    {'tool_name': 'Bash', 'tool_input': {'command': "curl -H 'Authorization: Bearer sk-abcdefghijklmnopqrstuvwxyz0123' x"}}]}, 1.0, 'round')
f = os.path.join(root, 'eca', 'usage.jsonl')
raw = open(f).read()
print('key' if 'sk-abcdefghijklmnopqrstuvwxyz0123' in raw else 'no key',
      '***' in json.loads(raw)['cli']['permission_denials'][0]['tool_input']['command'], oct(os.stat(f).st_mode & 0o777))
PY
)
eq masked-0600 'no key True 0o600' "$got"

# ---- eca-llm with stub CLIs, for a made-up agent folder in mode block ----
begin every-cli-guarded
A=$W/a; mkdir -p "$A/eca/guard" "$A/agent" "$W/cwd"; echo block >"$A/eca/guard/mode"
for c in claude codex pi agy; do      # it notes how it was started, then answers each line it is sent
  cat >"$W/bin/$c" <<STUB
#!/bin/sh
printf '%s\n' "\$@" >"$W/start-$c"
while read -r line; do
  id=\$(printf %s "\$line" | sed -n 's/.*"uuid": *"\([^"]*\)".*/\1/p')
  echo '{"type":"result","subtype":"success","is_error":false,"result":"stub ok","num_turns":1,"usage":{},"user_message_uuids":["'"\$id"'"]}'
done
STUB
  chmod +x "$W/bin/$c"
done
llm() { (cd "$W/cwd" && echo '{"round":[{"text":"hi"}]}' | PATH=$W/bin:$PATH AOS_AGENT_SELF=$A timeout 10 "$ECA/eca-llm" "$@"); }
for c in codex pi agy; do      # they have no hook: not started
  rc "$c-refused" 1 llm $c
  has "$c-says-why" "$c has no hook before a tool step" "$OUT"
  ok "$c-not-started" test ! -e "$W/start-$c"
done
rc claude-starts 0 llm claude
has claude-answers 'stub ok' "$OUT"
settings=$(sed -n '/^--settings$/{n;p}' "$W/start-claude")
hooks=$(py -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1]))["hooks"]["PreToolUse"]))' "$settings")
has claude-has-the-guard eca-guard-hook "$hooks"

begin names-told-apart
got=$(PYTHONPATH=$H/lib/base:$H/lib/llm/kernel:$H/lib/proc/top py - <<'PY'
import sys
sys.dont_write_bytecode = True
import llmkwords as W, topfmt
a, b, c = 'a/' + 'm' * 40, 'b/' + 'm' * 40, 'short'
s = W.cleaned([a, b, c])
print(s[a] != s[b], a.endswith(s[a].removeprefix('...')), b.endswith(s[b].removeprefix('...')), s[c], topfmt.fit('root/agents/worker', 10, keep_end=True))
PY
)
eq apart-and-end 'True True True short .../worker' "$got"
finish
