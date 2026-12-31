# tree-agent-mail.sh: agent-mail, an agent with four letters: two put by its delivery program, one sent to itself with --keep (in and out).
agent agent-mail
put() { printf '%s' "$1" | "$P/agent-mail/agent/mail/.exec" put >/dev/null; }
put '{"id":7,"from":"/x/y","to":"'"$P"'/agent-mail","title":"plain letter","text":"body","zz":{"a":[1,null]}}'
put '{"id":8,"from":"/x/z","to":"'"$P"'/agent-mail","title":"second letter","at":"2026-12-07T14:46:38Z","topic":"tp","status":"DONE"}'
echo body | aos req "$P/agent-mail" agent mail send --keep --to "$P/agent-mail" selfmail >/dev/null
wait_for 10 sh -c '[ "$(aos req "$1" agent mail ls -a | wc -l)" -eq 4 ]' x "$P/agent-mail"
