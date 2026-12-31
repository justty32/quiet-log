# Checks conversation delivery, ask timeouts, queued versus joined messages, and --from on the private fake agent.
set -o pipefail
. "${BASH_SOURCE[0]%/*}/check.sh"
setup "${AM_MAIN:-}"
record_model --model fake

# Say must return an id even while the agent cannot answer.
a ctl pause -t 1 >/dev/null || fail 'pause for say'
out=$(printf 'message from stdin\n' | a say) || fail 'say on stdin'
id=$(line_id "$out") || exit 1
out=$(a ask --queue --timeout .25 should be withdrawn); rc=$?
[[ $rc != 0 && $rc != 3 && $out == *withdrawn* ]] || fail "queued timeout exit $rc: $out"
a ctl resume >/dev/null || fail resume
listen_is "$id" 'echo: message from stdin'
h=$(a history ls -a -j) || fail 'read history after withdrawal'
[[ $h != *'should be withdrawn'* ]] || fail 'withdrawn message reached history'

# Wait for the model entry before treating the ask as taken; release only after its timeout reply.
arm
a ask -t 2.5 taken message > "$tmp/ask-out" &
ask_pid=$!
poll entered || fail 'taken ask never reached the model'
wait "$ask_pid"; rc=$?
ask_pid=
out=$(cat "$tmp/ask-out")
[[ $rc == 3 && $out == *timed\ out* && $out == *listen* ]] || fail "taken timeout exit $rc: $out"
id=$(line_id "$out") || exit 1
release
listen_is "$id" 'echo: taken message'

# The first fake reply calls a tool, giving the round another model step.
name=$tag
add_tool "$name" --name "$name" -- "$AM_TOOL" "$tmp/tool-runs"
arm
out=$(a say "use $name {}") || fail 'say tool prompt'
first=$(line_id "$out") || exit 1
poll entered || fail 'first model call did not reach gate'
out=$(a say joins this round) || fail 'say joined message'
joined=$(line_id "$out") || exit 1
out=$(a say --queue gets own round) || fail 'say queued message'
queued=$(line_id "$out") || exit 1
release
answer=$(a listen "$first") || fail 'first round answer'
listen_is "$joined" "$answer"
listen_is "$queued" 'echo: gets own round'
python3 - "$tmp" "$first" "$joined" "$queued" <<'PY' || fail 'model did not receive the joined and queued rounds separately'
import json, pathlib, sys
root, first, joined, queued = sys.argv[1:]
rounds = [[x['id'] for x in json.loads(p.read_text())['request']['round']] for p in pathlib.Path(root).glob('call-*.json')]
assert [first, joined] in rounds and [queued] in rounds
assert not any(queued in r and first in r for r in rounds)
PY
out=$(printf 'chat one\nchat two\n' | a chat) || fail chat
equal "$out" $'echo: chat one\necho: chat two' 'chat answers in input order'

# from.md: a given speaker is kept in history, events and the model input; none is filled in without --from.
speaker=$tmp/nobody
add_hook before_received -b -- "$AM_HOOK" "$tmp"
add_hook received -- "$AM_HOOK" "$tmp"
equal "$(a ask -t 2 --from "$speaker" asks so)" 'echo: asks so' 'ask with --from answers the caller'
equal "$(printf 'chat says so\nchat again\n' | a chat --from "$speaker")" $'echo: chat says so\necho: chat again' 'chat --from'
equal "$(AOS_AGENT_SELF="$speaker" a ask -t 2 no sender)" 'echo: no sender' 'ask without --from'
out=$(a say --from "$speaker" says so) || fail 'say --from'
id=$(line_id "$out") || exit 1
listen_is "$id" 'echo: says so'
a history ls -a -j > "$tmp/history" || fail 'read JSON history'
out=$(a history ls -a) || fail 'read plain history'
[[ $out == *user*"$speaker"*'says so'* ]] || fail 'history ls did not print the speaker'
have_events() { [[ $(cat "$tmp"/*received-*.json 2>/dev/null | grep -o '"says so"' | wc -l) == 2 ]]; }
poll have_events || fail 'the received hooks did not record the message'
python3 - "$tmp" "$speaker" <<'PY' || fail 'speaker differs between history, event and model records'
import json, pathlib, sys
root, speaker = pathlib.Path(sys.argv[1]), sys.argv[2]
texts = {'asks so', 'chat says so', 'chat again', 'no sender', 'says so'}
history = [json.loads(l) for l in (root / 'history').read_text().splitlines()]
calls = [json.loads(p.read_text())['request'] for p in root.glob('call-*.json')]
for rows in (history, [e for c in calls for e in c['round']], [e for c in calls for e in c['history'] if e['role'] == 'user'],
             *([json.loads(p.read_text()) for p in root.glob(k + '-*.json')] for k in ('before_received', 'received'))):
    rows = [e for e in rows if e.get('text') in texts and e.get('role', 'user') == 'user']
    assert {e['text'] for e in rows} == texts, rows
    for e in rows:
        assert e.get('from') == (None if e['text'] == 'no sender' else speaker), e
PY
