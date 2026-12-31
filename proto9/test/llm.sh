#!/usr/bin/env bash
# llm.sh: the llm kernel: no key in what is said or kept, reload all or nothing, the "calls" limit exact, the ledger's "from", pictures judged first.
. "$(dirname "$(realpath "$0")")/lib.sh"
KEY=sk-made-up-4242abcd; K1=madeupkeyone; K2=madeupkeytwo
q() { timeout 12 aos req "$@"; }
llm() { q "$L" llm "$@" </dev/null 2>&1; }
ask() { printf '{"history":[{"role":"user","text":"%s"}]}' "${2:-hello}" | q "$L" llm call "${@:3}" --model "$1" 2>&1; }
kernel() {   # kernel NAME FOLDER JSON: an llm kernel with this conf.json; sets L
  mkdir -p "$2"; cp -a "$H/src/llm/." "$2/"; ln -sf "$H/lib/llm/kernel/llm-kernel" "$2/.exec"; printf '%s\n' "$3" >"$2/llm/conf.json"
  OUT=$(k exec --name "$1" --log log "$2" 2>&1) || fail kernel "$OUT"; L=$R/kernel/procs/$1; wait_for 8 q "$L" llm status
}

fake_llm; printf '%s\n' "$KEY" >"$W/key"; chmod 600 "$W/key"
printf 'sk-nothing' >"$W/nokey"; mkdir "$W/pic"
tree_up "$W/r"
kernel L "$W/src" "$(printf '{"limit": 6, "presets": [], "models": [{"name": "fake", "llm": ["%s"]},
  {"name": "keyed", "key_file": "%s", "openai": {"url": "%s", "model": "m"}},
  {"name": "up", "media": ["image"], "openai": {"url": "%s", "model": "m"}}]}' "$FAKE" "$W/key" "$FAKE_URL" "$FAKE_URL")"

begin no-key-in-errors
# the masking itself: an upstream's error body with the key escaped, read as UTF-16; and the same without what forces that reading
ok masked env PYTHONPATH="$H/lib/base" python3 -c 'import sys
sys.dont_write_bytecode = True
import aos_path, oaicli
key = sys.argv[1]
esc = "".join("\\u%04x" % ord(c) for c in key)
for first in ("\u0100 ", ""):
    out = oaicli.body_text(("{\"error\": {\"message\": \"%sbad key %s, again %s\"}}" % (first, key, esc)).encode("utf-16-le"), key)
    assert key not in out and esc not in out and "u0073" not in out, "flat-escaped-key: " + repr(out[:200])
assert "***" in out and "bad key" in out, "flat-ascii-kept: " + repr(out[:200])' "$KEY"
# a real call the upstream refuses with an error that echoes the key: through the kernel, and by the direct program
printf '{"history":[{"role":"user","text":"fail 401"}]}' | q "$L" llm call --model keyed >"$W/call.out" 2>"$W/call.err"
eq call-failed 1 $?
has upstream-echoed 'refused Bearer ***' "$(cat "$W/call.out")"
ok key-was-sent grep -q "Bearer $KEY" "$FAKE_LOG"
rc direct 1 env K="$KEY" timeout 10 "$H/lib/llm/openai-text" --url "$FAKE_URL" --model m --key-env K <<<'{"history":[{"role":"user","text":"fail 401"}]}'
has direct-echoed 'refused Bearer ***' "$OUT"
printf %s "$OUT" >"$W/direct.out"
ok booked grep -q '"model": "keyed".*"rc": 1' "$L"/llm/ledger/*
eq key-nowhere '' "$(grep -rlsF -D skip -e "$KEY" "$R" "$W/call.out" "$W/call.err" "$W/direct.out")"

begin calls-limit-exact
limit() { printf '[{"cost": "calls", "who": "%s", "per": "total", "max": %s, "then": "refuse"}]\n' "$1" "$2" >"$L/llm/limits.json"; }
rcs() { local s=; for _ in $(seq "$1"); do ask fake hello --from three >/dev/null; s="$s$? "; done; echo "${s% }"; }
limit three 3
eq three-then-refused '0 0 0 5' "$(rcs 4)"
ok set-4 q "$L" llm limit set 1 4
eq refused-not-counted '0 5' "$(rcs 2)"
limit par 3
pids=()
for i in 1 2 3 4 5 6; do ask fake 'slow 1' --from par >/dev/null & pids+=($!); done
for i in "${!pids[@]}"; do wait "${pids[i]}"; pids[i]=$?; done
got=$(printf '%s\n' "${pids[@]}" | sort | tr '\n' ' ')
eq six-at-once '0 0 0 5 5 5 ' "$got"
rm "$L/llm/limits.json"

begin ledger-from
LEDGER=$L/llm/ledger/$(date -u +%F); cp "$LEDGER" "$W/ledger.old"
froms() { tail -n +"$(($(wc -l <"$W/ledger.old") + 1))" "$LEDGER" | py -c 'import json, sys
print(" ".join(json.loads(l)["from"] for l in sys.stdin))'; }
agent_up a
A=$R/kernel/procs/a
ok via-kernel ag a llm set "$H/bin/aos" req "$L" llm call --model fake
has answered 'echo: hello' "$(ag a ask hello)"
eq agent-ledger-from "$A" "$(froms)"
ask fake hello --from shell >/dev/null
printf '{"agent":"viaagent","history":[{"role":"user","text":"x"}]}' | q "$L" llm call --model fake --from wins >/dev/null
eq from-wins "$A shell wins" "$(froms)"
ok old-lines-kept cmp -n "$(wc -c <"$W/ledger.old")" "$W/ledger.old" "$LEDGER"

begin pictures-judged-first
P=$W/pic
py - "$P" <<'PY'
import os, struct, sys, zlib
d = sys.argv[1] + '/'
def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b))
open(d + 'ok.png', 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
                               + chunk(b'IDAT', zlib.compress(b'\0' * 4)) + chunk(b'IEND', b''))
open(d + 'secret.txt', 'w').write('SECRET-WORDS\n')
os.mkfifo(d + 'fifo')
PY
pic() {   # pic PATH: a call to "up" with that picture
  printf '{"history":[{"role":"user","text":"look","media":[{"type":"image","mime":"image/png","path":"%s"}]}]}' "$1" |
    q "$L" llm call --model up 2>&1
}
rc picture-goes 0 pic "$P/ok.png"
sent=$(wc -l <"$FAKE_LOG")
rc not-a-picture 2 pic "$P/secret.txt"
has not-a-picture-says 'is not a png' "$OUT"
rc fifo 2 pic "$P/fifo"
has fifo-says 'is not a file' "$OUT"
# the address space of L is capped first: read on, an endless file would end it and not the machine
pid=$(k ls -j | py -c 'import json, sys
print(next(d["pid"] for d in map(json.loads, sys.stdin) if d["id"] == "L"))')
if need prlimit; then
  ok capped prlimit --as=3072000000 --pid "$pid"
  if grep -Eq '^Max address space +3072000000 ' "/proc/$pid/limits"; then
    rc device 2 pic /dev/zero
    has device-says 'is not a file' "$OUT"
  else fail device "L has no address space limit: /dev/zero not tried"; fi
fi
eq nothing-sent "$sent" "$(wc -l <"$FAKE_LOG")"
ok secret-not-sent no grep -qE 'SECRET-WORDS|U0VDUkVU' "$FAKE_LOG"

begin reload-all-or-nothing      # a kernel of its own, one call sent at a time
cat >"$W/say" <<'EOS'
#!/bin/sh
# say NAME [GATE]: answers with its name and key; with GATE (a FIFO) it says it is here and waits to be let go
d=$(dirname "$0"); cat >/dev/null
printf '%s\n' "$LLM_API_KEY" >"$d/got.$1"
if [ -n "$2" ]; then : >"$2.in"; read -r _ <"$2"; fi
printf '{"text": "%s key=%s", "calls": []}\n' "$1" "$LLM_API_KEY"
EOS
chmod +x "$W/say"; mkfifo "$W/gate"
printf '%s\n' "$K1" >"$W/key2"; chmod 600 "$W/key2"
m() { printf '{"name": "%s", "llm": ["%s/say", "%s"], "flags": []%s}' "$1" "$W" "$1" "${2:+, \"key_file\": \"$W/key2\"}"; }
list() { local IFS=,; printf '{"limit": 1, "presets": [], "models": [%s]}\n' "$*"; }
HELD="{\"name\": \"held\", \"llm\": [\"$W/say\", \"held\", \"$W/gate\"], \"flags\": []}"
kernel M "$W/src2" "$(list "$HELD" "$(m gone keyed)" "$(m a)" "$(m k keyed)")"
queue_has() { llm queue | grep -q "$1"; }
ask held >"$W/c1" & p1=$!
wait_for 8 test -e "$W/gate.in"
ask gone >"$W/c2" & p2=$!
wait_for 5 queue_has 'waiting 1'
printf '%s\n' "$K2" >"$W/key2"
list "$(m a)" "$(m k keyed)" "$(m b)" >"$W/src2/llm/conf.json"
rc reloads 0 llm reload --from tester
has says-gone 'gone: held, gone' "$OUT"
has says-rotated 'changed: k' "$OUT"
ok release timeout 3 sh -c 'echo >"$0"' "$W/gate"
wait $p1; r1=$?; wait $p2; eq both-answered '0 0' "$r1 $?"
has running-call-answered '"held key=' "$(cat "$W/c1")"
has waiting-call-answered '"gone key=***"' "$(cat "$W/c2")"
eq waiting-kept-its-key "$K1" "$(cat "$W/got.gone")"
rc removed-unknown 2 ask gone
has new-key '"k key=***"' "$(ask k)"
eq model-got-new "$K2" "$(cat "$W/got.k")"
cp "$L/llm/models" "$W/models.was"
list "$(m a)" "$(m c)" '{"name": "bad"}' >"$W/src2/llm/conf.json"
rc bad-list-refused 1 llm reload --from tester
has names-the-bad "model 'bad' left out" "$OUT"
rc good-new-not-taken 2 ask c
has old-still-answers '"b key=' "$(ask b)"
ok files-as-they-were cmp "$W/models.was" "$L/llm/models"
begin limits-stay      # a tree taken down and built again has its limits; a hand's change is kept
B=$W/lim; mkdir -p "$B/llm"; cp "$H/src/llm/meta.json" "$B/"; printf '{"models": [{"name": "fake", "llm": ["%s"]}]}\n' "$FAKE" >"$B/llm/conf.json"
cat >"$W/lim.py" <<'PY'
from aos_blueprint import blueprint, proc, var
calls = {'cost': 'calls', 'who': 'all', 'per': 'total', 'max': 1, 'then': 'refuse', 'model': var('model')}
slots = {'cost': 'running', 'who': 'all', 'per': 'now', 'max': 2, 'then': 'wait'}
blueprint({'lk': proc(var('src'), limits={'llm': [calls]}), 'ek': proc('$AOS_HOME/src/eca-kernel', limits={var('d'): [slots]})})
PY
bp() { timeout 14 aos-blueprint "$@" </dev/null; }      # the installed one; kernel.sh runs the one of the repo
bv() { bp "$1" "$W/lim.py" "$R" --var src="$B" --var model="${2:-fake}" --var d="${3:-eca-kernel}"; }
rc no-such-model 2 bv build other
rc no-such-level 2 bv build fake attention
hasnt nothing-started ek "$(k ls)"
ok build bv build; L=$R/kernel/procs/lk; E=$R/kernel/procs/ek
has listed '"max": 1' "$(llm limit ls)"
eq over-is-refused '0 5' "$(rcs 2)"
rc destroy 0 bv destroy
ok built-again bv build
has listed-again '"max": 1' "$(llm limit ls)"
ok by-hand q "$L" llm limit set 1 7
rm "$E/eca-kernel/limits.json"
eq none-is-said "no limits: there is no $E/eca-kernel/limits.json" "$(q "$E" eca-kernel limit ls 2>&1)"
ok build-over bv build
has hand-told "differs $L/llm/limits.json" "$OUT"
has put-back "done write $E/eca-kernel/limits.json" "$OUT"
has hand-kept '"max": 7' "$(llm limit ls)"
bp read "$R" >"$W/back.py"
ok build-what-was-read bp build "$W/back.py" "$R"
has read-the-limits "there write $L/llm/limits.json" "$OUT"
eq no-difference 0 "$(grep -c "^differs .*limits" <<<"$OUT")"
finish
