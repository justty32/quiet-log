# tree-llm-kernel.sh: llm-kernel (src/llm) and agent-llm (an agent with llm added, a list of its own and one preset); each has made one fake call.
start llm-kernel --log llm.log "$H/src/llm"
agent agent-llm
mkdir "$P/agent-llm/llm"
cat >"$P/agent-llm/llm/conf.json" <<EOS
{"models": [{"name": "fake", "about": "fake model of the llm fixture", "llm": ["$FAKE"], "flags": ["temperature"]}],
 "presets": [{"name": "lk-preset", "model": "fake", "args": ["--temperature", "0.2"]}]}
EOS
must agent-llm aos req "$P/agent-llm" ext add llm
for n in llm-kernel agent-llm; do
  up "$n" llm status
  echo '{"history": [{"role": "user", "text": "hello"}]}' | aos req "$P/$n" llm call --model fake --from lk-builder >/dev/null
  must "$n" sh -c 'ls "$1/llm/ledger" | grep -q .' x "$P/$n"
done
must agent-llm sh -c 'aos req "$1" llm presets | grep -q "^lk-preset"' x "$P/agent-llm"
