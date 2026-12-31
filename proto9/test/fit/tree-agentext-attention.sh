# tree-agentext-attention.sh: agent-att (carries attention, empty queue) and agent-att-q (the user "back", one ask and one note queued, a standard.json).
for n in agent-att agent-att-q; do
  agent "$n"
  must "$n" aos req "$P/$n" ext add attention
done
q=$P/agent-att-q
python3 "$H/lib/llm/userstate.py" "$q" back "back in 5 min" >/dev/null
echo '{"lang": null}' >"$q/attention/standard.json"
echo '{"title":"decl fixture ask","text":"queued by the builder"}' | aos req "$q" attention ask --from "$q" >/dev/null
echo '{"title":"decl fixture note"}' | aos req "$q" attention notify --from "$q" >/dev/null
must agent-att-q sh -c 'aos req "$1" agent status | grep -q "^user-state back"' x "$q"
must agent-att-q sh -c '[ "$(aos req "$1" attention ls -j | grep -cE "\"type\": \"(ask|notify)\"")" -eq 2 ]' x "$q"
