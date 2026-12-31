# tree-test-llm-kernel.sh: tl-kernel, an llm kernel of two fake models that note each request, and tl-carrier, an agent with llm added.
export TL_KERNEL=$P/tl-kernel TL_CARRIER=$P/tl-carrier TL_FAKE=$FAKE TL_SENT=$W/tl-sent
s=$W/src/tl; cp -r "$H/src/llm" "$s"; chmod -R u+w "$s"; mkdir "$TL_SENT"
cat >"$s/tl-model" <<'SH'
#!/bin/sh
# Records each request reaching the fixture model, then runs fake-llm.
d=$1; fake=$2; model=$3; shift 3
in=$(mktemp "$d/$model.XXXXXX") || exit 1
cat > "$in" || exit 1
if grep -qF '"tl_rc2":true' "$in"; then
  exec "$fake" --model tl-not-a-fake-model < "$in"
fi
exec "$fake" "$@" < "$in"
SH
chmod +x "$s/tl-model"
python3 - "$s" "$FAKE" "$TL_SENT" <<'PY'
import json, sys
src, fake, sent = sys.argv[1:]
models = [dict(name=n, about='Local fake model for the test fixture.', llm=[src + '/tl-model', sent, fake, n], flags=['temperature', 'top_p'], timeout=4)
          for n in ('tl-first', 'tl-other')]
presets = [dict(name='tl-preset', model='tl-first', args=['--temperature', '0.2', '--top-p', '0.9'])]
json.dump(dict(limit=1, models=models, presets=presets), open(src + '/llm/conf.json', 'w'))
PY
start tl-kernel --log log "$s"
up tl-kernel llm status
agent tl-carrier
mkdir "$TL_CARRIER/llm"
printf '{"models": [{"name": "tl-carried", "about": "Local fake model for the carrier fixture.", "llm": ["%s"], "timeout": 4}]}\n' "$FAKE" >"$TL_CARRIER/llm/conf.json"
must tl-carrier aos req "$TL_CARRIER" ext add llm
up tl-carrier llm status
