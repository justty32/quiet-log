#!/usr/bin/env bash
# agent.sh: an agent loses nothing and drops only what it is told to: across a kill, a full file, a bad save.json, cancel, clear, compact and fork.
. "$(dirname "$(realpath "$0")")/lib.sh"
P() { echo "$R/kernel/procs/$1"; }
line1() { ag "$1" status | head -n 1; }
in_state() { [ "$(line1 "$1")" = "$2" ]; }
hist() { ag "$1" history ls -a; }
restart() { OUT=$(k kill "$1" 2>&1 && k start "$1" 2>&1) || fail restart "$OUT"; wait_for 8 ag "$1" status; }
pid_of() { k ls -j | py -c 'import json, sys
print(next(d.get("pid") or "" for d in map(json.loads, sys.stdin) if d["id"] == sys.argv[1]))' "$1"; }

begin queued-survives-kill
tree_up "$W/r"
for n in q full bad d g; do agent_up $n & done; wait
ag q say "slowonce $W/once 6 first" >/dev/null
wait_for 5 in_state q busy
m=$(ag q say --queue 'second one')
wait_for 3 grep -q 'second one' "$(P q)/agent/save.json"
p=$(pid_of q); kill -9 "$p"; wait_for 5 gone "$p"
wait_for 5 k start q; wait_for 8 ag q status
ag q say third >/dev/null
has answered 'second one' "$(timeout 8 aos req "$(P q)" agent listen "$m" 2>&1 </dev/null)"
has in-history 'second one' "$(hist q)"

begin save-cannot-be-written      # no file of this agent may pass 8 KB: the limit of "ulimit -f 8", put on it alone
if need prlimit; then
  F=$(P full)
  ok limit prlimit --fsize=8192 --pid "$(pid_of full)"
  big=$(printf 'x%.0s' {1..9000})
  has goes-on 'echo: xxx' "$(ag full ask -t 8 "$big" 2>&1)"
  has goes-on-again 'two' "$(ag full ask -t 8 two 2>&1)"
  has warns 'save.json cannot be written (File too large)' "$(ag full status)"
  eq logged-once 1 "$(grep -c 'save\.json cannot be written' "$F/log")"
  rc letter-refused 1 ag q mail send --to "$F" "$big"
  has letter-says-why 'cannot save its mailbox' "$OUT"
  rc letter-not-in-box 0 ag full mail ls
  eq box-empty '' "$OUT"
  rc timer-refused 1 ag full timer add --name odd --every 1h -- /bin/true "$big"
  has timer-says-why 'not added' "$OUT"
  rc timer-not-listed 0 ag full timer ls
  eq list-empty '' "$OUT"
  k kill q >/dev/null      # a letter sent by the full one while the other is down arrives once
  rc letter-goes-out 0 ag full mail send --to "$(P q)" onlyletter
  k start q >/dev/null; wait_for 8 ag q status
  eq arrives-once 1 "$(ag q mail ls | grep -c onlyletter)"
fi

begin unreadable-save-not-started
S=$(P bad)/agent/save.json
k kill bad >/dev/null
printf '{not json' >"$S"; cp "$S" "$W/save.bad"
k start bad >/dev/null 2>&1
wait_for 8 grep -q 'save\.json' "$(P bad)/log"
wait_for 5 no is bad running
ok not-answering no ag bad status
ok file-as-it-was cmp "$S" "$W/save.bad"

begin cancel-takes-one
ag d ctl pause >/dev/null
a=$(ag d say alpha); b=$(ag d say bravo)
rc takes-back 0 ag d ctl cancel "$b"
restart d
rc still-cancelled 1 ag d listen "$b"
has says-cancelled 'error: cancelled' "$OUT"
c=$(ag d say charlie)
eq the-others-go 'echo: alpha | charlie' "$(ag d listen "$a")"
eq queued-one-too 'echo: alpha | charlie' "$(ag d listen "$c")"
h=$(hist d); has has-alpha alpha "$h"; hasnt never-in-history bravo "$h"

begin read-file-line-numbers
rf() { printf '{"path": "%s"%s}' "$W/rf" "$1" | "$AOS_HOME/tool/base/read_file/.exec" 2>&1; }
printf 'a\r\n\n\fc\xe2\x80\xa8d\n7\tx\nlast' >"$W/rf"      # \r\n, an empty line, \f and U+2028 (no line ends), a line that looks numbered, no last \n
eq as-it-is "$(cat "$W/rf")" "$(rf)"; eq false-is-as-it-is "$(cat "$W/rf")" "$(rf ', "line_numbers": false')"
eq numbered "$(awk '{print NR "\t" $0}' "$W/rf")" "$(rf ', "line_numbers": true')"
eq from-start "$(printf '4\t7\tx\n[more] lines 4 to 4 shown (4 of 19 bytes); next: "start": 5')" "$(rf ', "line_numbers": true, "start": 4, "lines": 1')"
eq numbers-count "$(printf '1\ta\r\n[more] lines 1 to 1 shown (3 of 19 bytes); next: "start": 2')" "$(rf ', "line_numbers": true, "max_bytes": 7')"
: >"$W/rf"; has empty '[empty]' "$(rf ', "line_numbers": true')"

begin python-req-never-says-done      # tool/lib/aos_tool/req.py: what was refused, or may have been done, always raises
mkdir -p "$W/fk/bin"; printf '%s\n' '#!/bin/sh' 'shift 2; [ "$1 $2" = "kernel ls" ] && { echo "{\"id\": \"p\"}"; exit; }' '[ "$1 $2" = "kernel rm" ] && exit "$RM"' \
  '[ "$1" = held ] && exec tail -f /dev/null' '[ "$1" = own ] && { echo "aos: OSError: x" >&2; exit 1; }' '[ "$1 $2" = "agent ask" ] && set -- 3' \
  '[ "$1" = 9 ] && kill -9 $$; echo "said why"; echo m7; exit "$1"' >"$W/fk/bin/aos"; chmod +x "$W/fk/bin/aos"
kinds='0:done 1:NotDone 2:NotDone 126:NotDone 127:NotDone 3:Pending 4:Unknown 124:Unknown 125:Unknown 137:Unknown 9:Unknown'
kinds+=' own:Unknown held:Unknown rm0:Unknown rm1:NotDone rm125:Unknown ask:Pending,m7'
eq each-its-kind "$kinds" "$(AOS_HOME=$W/fk py - "$H/lib" <<'PY'
import os, sys
sys.dont_write_bytecode = True; sys.path.append(sys.argv[1])
from aos_tool import req
def kind(name, f, *a, **kw):
    try: f(*a, **kw); return name + ':done'
    except req.ReqError as e: return f'{name}:{type(e).__name__}' + (',' + e.id if name == 'ask' else '')
got = [kind(w, req.run, '/x', w, timeout=0.5 if w == 'held' else 10) for w in '0 1 2 126 127 3 4 124 125 137 9 own held'.split()]
for c in '0 1 125'.split():
    os.environ['RM'] = c; got.append(kind('rm' + c, req.rm, '/x', 'p'))
print(*got, kind('ask', req.ask, '/x', 'hi'))
PY
)"

begin listen-in-order
one=$(ag d say one); wait_for 8 in_state d idle
ag d say two >/dev/null; wait_for 8 in_state d idle
eq first 'echo: one' "$(ag d listen)"
restart d
eq then-second 'echo: two' "$(ag d listen)"
rc nothing-again 2 ag d listen

begin clear-and-rm-only-what-is-named
ag d history rm --all >/dev/null
for e in e1 e2 e3 e4; do printf %s $e | timeout 8 aos req "$(P d)" agent history append >/dev/null; done
rc rm-one 0 ag d history rm 2
rc rm-last 0 ag d history rm -- -1
eq the-rest 'e1 e3 ' "$(hist d | cut -f3 | tr '\n' ' ')"
ag d goal set -n 1 -m 1 'keep this goal' >/dev/null
ag d ask -t 8 hi >/dev/null
said() { [ "$(hist d | grep -c assistant)" -ge 3 ] && in_state d idle; }
wait_for 8 said      # the round, its one reminder, and the round that says the goal is paused
total=$(ag d tokens | grep '^total')
has had-total total "$total"
rc clear 0 ag d clear
rc history-read 0 hist d
eq emptied '' "$OUT"
eq total-kept "$total" "$(ag d tokens | grep '^total')"
has goal-kept 'keep this goal' "$(ag d goal)"
eq old-answer-kept 'echo: one' "$(ag d listen "$one")"

# ---- compact: the model and a tool are held on files (NAME.started said by the held; NAME.go, a FIFO, opened by us) ----
cat >"$W/wllm" <<'PY'
#!/usr/bin/env python3
import json, os, re, subprocess, sys
W = os.path.dirname(os.path.realpath(__file__))
raw = sys.stdin.buffer.read()
hist = json.loads(raw).get('history') or []
last = hist[-1].get('text', '') if hist and hist[-1].get('role') == 'user' else ''
m = re.search(r'\bhold (\w+)', last)
if m and not os.path.exists(f'{W}/{m[1]}.started'):
    open(f'{W}/{m[1]}.started', 'w').close()
    open(f'{W}/{m[1]}.go').read()
p = subprocess.run([open(W + '/fake').read()] + sys.argv[1:], input=raw, capture_output=True)
sys.stdout.buffer.write(p.stdout)
sys.exit(p.returncode)
PY
cat >"$W/ttool" <<'PY'
#!/usr/bin/env python3
import json, os, sys
W = os.path.dirname(os.path.realpath(__file__))
if sys.argv[1:] == ['tooldef']:
    print(json.dumps({'name': 'ttool', 'description': 'holds on a file', 'inputSchema': {'type': 'object', 'properties': {'name': {'type': 'string'}}}}))
    sys.exit(0)
name = json.load(sys.stdin)['name']
open(f'{W}/{name}.started', 'w').close()
open(f'{W}/{name}.go').read()
print('held ' + name)
PY
printf %s "$FAKE" >"$W/fake"; chmod +x "$W/wllm" "$W/ttool"; mkfifo "$W/sum.go" "$W/b.go"
go() { ok "release-$1" timeout 3 sh -c ': >"$0"' "$W/$1.go"; }
compacts() { grep -c 'compact (compacted' "$(P g)/log"; }
compacted() { [ "$(compacts)" = 1 ]; }

begin compact-keeps-history
ok wrapper ag g llm set "$W/wllm" --model fake
ok tool ag g tools add --name ttool "$W/ttool"
ag g ask -t 8 kept-one >/dev/null; ag g ask -t 8 kept-two >/dev/null
# the caller leaves during the model call
timeout 14 aos req "$(P g)" agent compact -k 0 'hold sum' >/dev/null 2>&1 </dev/null & caller=$!
wait_for 8 test -e "$W/sum.started"
kill $caller; wait $caller
go sum
wait_for 8 compacted
has summary-in-history 'summary of' "$(hist g)"
# no stop between steps within the time limit: a tool holds the round
ag g ask -t 12 'use ttool {"name":"b"}' >"$W/b.ask" 2>&1 & asker=$!
wait_for 8 test -e "$W/b.started"
before=$(hist g); has held-round summary "$before"
ok limit-1s ag g llm timeout 1
rc times-out 1 ag g compact -k 0
has says-timed-out 'timed out after 1 s before the model call' "$OUT"
eq history-same "$before" "$(hist g)"
ok limit-back ag g llm timeout 60
go b; wait $asker
has round-went-on 'held b' "$(cat "$W/b.ask")"

begin merge-keeps-own      # "src merge" takes what is new in the source, and leaves what the agent changed or removed
S=$W/src; cp -r "$H/src/fsm-text" "$S"; echo base >"$S/agent/system"
agent_up m "$S"
M() { timeout 14 aos req "$(P m)" "$@" 2>&1; }
ok own-text M agent system set < <(echo own)
ok own-removal M agent tools rm now
echo theirs >"$S/agent/system"
printf '%s\n' '#!/bin/sh' 'echo '\''{"name":"added","description":"d","inputSchema":{"type":"object","properties":{}}}'\' >"$S/agent/tools/added"
chmod +x "$S/agent/tools/added"
has conflict-shown 'conflict agent system' "$(M src diff)"
ok merges M src merge
eq own-text-stays own "$(M agent system)"
eq removed-stays-removed-new-comes added "$(M agent tools ls | cut -f1 | grep -x 'now\|added')"

begin fork-copies-history
wait_for 8 in_state g idle
k kill g >/dev/null
sum=$(sha256sum <"$(P g)/agent/save.json")
rc forks 0 timeout 8 aos-fork "$R" g child --apply
ok same-history py -c 'import json, sys
a, b = (json.load(open(p + "/agent/save.json"))["history"] for p in sys.argv[1:])
assert a and a == b, (len(a), len(b))' "$(P g)" "$(P child)"
eq parent-unchanged "$sum" "$(sha256sum <"$(P g)/agent/save.json")"
finish
