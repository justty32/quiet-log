#!/usr/bin/env bash
# eca.sh: an eca loses or repeats no words, leaves no CLI behind, kills no stranger, stays in its memory limit and box, and can always be left.
. "$(dirname "$(realpath "$0")")/lib.sh"
export PATH=$W/bin:$PATH TMUX_TMPDIR=$TMPDIR CLAUDE_CONFIG_DIR=$W/conf; unset TMUX
L=$W/work; mkdir -p "$L"; cp "$HERE/stub/cli.py" "$W/bin/claude"; chmod +x "$W/bin/claude"
[ "$(command -v claude)" = "$W/bin/claude" ] || { fail stub-not-first "claude is $(command -v claude)"; exit 1; }
sock() { echo "aos-eca-$(printf %s "$R/kernel/procs/$1" | sha1sum | cut -c1-10)"; }
A() { local n=$1; shift; timeout 14 aos req "$R/kernel/procs/$n" agent "$@" </dev/null 2>&1; }
E() { local n=$1; shift; timeout 14 aos req "$R/kernel/procs/$n" eca "$@" </dev/null 2>&1; }
in_log() { grep -q -- "$2" "$L/$1.log"; }   # what its CLI noted
lines() { grep -c -- "$2" "$L/$1.log"; }
new() { local n=$1; shift; k exec --name "$n" --log log --cwd "$L" "$@" "$H/src/eca-claude" >/dev/null 2>&1; wait_for 10 A "$n" status; }
press() { tmux -L "$(sock "$1")" send-keys -t "$(sock "$1")" "${@:2}"; }
type_in() { wait_for 8 in_log "$1" '^READY'; press "$1" -l -- "$2"; press "$1" Enter; }
line_of() { A "$1" llm set "$H/bin/aos-eca-llm" claude "${@:2}" >/dev/null; }

retry() {
  eq answered-and-joined '[True, True, True, True]' "$(py "$HERE/eca.py" retry "$H/lib" "$TMPDIR")"
}

late() {
  need tmux || return
  line_of late --a2a-wait 1; E late open >/dev/null
  type_in late /model; wait_for 5 in_log late '^MENU'
  A late say say-one >/dev/null
  stalled() { [[ $(A late status) == *waiting:* ]]; }
  wait_for 8 stalled; press late -l 1
  hist() { A late history ls | grep -q "$1"; }
  wait_for 8 hist 'stub (screen) say-one'
  has next-is-its-own 'stub (screen) say-two' "$(A late ask -t 10 say-two)"
  eq went-on-once 1 "$(grep -c 'the round goes on' "$R/kernel/procs/late/log")"
  eq put-in-once 1 "$(lines late 'IN screen.*say-one')"
}

person() {
  need tmux || return
  line_of person --a2a-wait 5; E person open >/dev/null
  type_in person 'HOLD my-own'; wait_for 5 in_log person 'IN screen.*my-own'
  A person say say-one >/dev/null; wait_for 8 in_log person 'IN screen.*say-one'
  A person ctl cancel >/dev/null
  wait_for 8 grep -q 'cancelled while its words were already taken into a turn a person started' "$R/kernel/procs/person/log"
  : >"$L/go-person"; wait_for 5 in_log person '^STOP'
  ok no-escape no in_log person '^ESC'
}

yielded() {
  need tmux || return
  A yield ask -t 14 -k 'say-first HOLD NOTERM' >"$W/first" & local first=$!
  wait_for 8 in_log yield 'IN off.*say-first'
  local t0=${EPOCHREALTIME/./}
  rc open-yield 0 E yield open --yield
  ok grace-3-s test $((${EPOCHREALTIME/./} - t0)) -ge 2500000
  ok old-cli-gone gone "$(awk '/^IN off/ {print $3; exit}' "$L/yield.log")"
  A yield ask -t 14 --queue -k say-q >"$W/q" & local q=$!
  wait_for 5 grep -q say-q "$R/kernel/procs/yield/agent/save.json"
  eq held-while-open 1 "$(lines yield '^IN ')"
  : >"$L/go-yield"; type_in yield /exit
  wait $first; eq first-answered 0 $?; wait $q; eq queued-answered 0 $?
  eq reran-once 2 "$(lines yield 'IN off.*say-first')"
  local after; after=$(grep '^IN off' "$L/yield.log" | sed 1d | grep -o 'a person opened your screen\|say-first\|say-q' | tr '\n' ' ')
  eq rerun-then-queue 'a person opened your screen say-first say-q ' "$after"
}

up() { awk '/^PPid:/ {print $2}' "/proc/$1/status"; }
kill9() {
  local n cli child keeper llm agent asks=() all=()
  for n in kk kl ka; do A $n ask -t 14 HANG >/dev/null & asks+=($!); done
  for n in kk kl ka; do
    wait_for 8 in_log $n '^HANG' || return
    read -r _ cli child < <(grep '^HANG' "$L/$n.log"); keeper=$(up "$cli")
    until tr '\0' ' ' <"/proc/$keeper/cmdline" | grep -q 'eca-llm _keep'; do keeper=$(up "$keeper"); [ "$keeper" -gt 1 ] || { fail no-keeper "$n"; return; }; done
    llm=$(up "$keeper"); agent=$(up "$llm")
    while tr '\0' ' ' <"/proc/$agent/cmdline" | grep -q eca-llm; do agent=$(up "$agent"); done
    case $n in kk) kill -9 "$keeper";; kl) kill -9 "$llm";; ka) kill -9 "$agent";; esac
    all+=("$n $cli $child $keeper")
  done
  for n in "${all[@]}"; do read -r n cli child keeper <<<"$n"; wait_for 6 gone "$cli" "$child" "$keeper" && pass "$n-gone"; done
  kill "${asks[@]}" 2>/dev/null
}

reused() {
  local X=$R/kernel/procs/reused a b
  setsid "$STAY" /dev/null </dev/null >/dev/null 2>&1 & a=$!
  setsid "$STAY" /dev/null </dev/null >/dev/null 2>&1 & b=$!
  record() {   # a CLI on record with these pids, but another start time
    mkdir -p "$X/eca/interject"; printf '{"keeper": [%s, "1"], "cli": [%s, "1"], "agent": null}' "$a" "$b" >"$X/eca/interject/cli"; }
  record; rc close-finds-nothing 0 E reused close
  has says-none 'no screen open' "$OUT"; ok record-dropped test ! -e "$X/eca/interject/cli"
  ok alive-after-close kill -0 "$a" "$b"
  record; ok agent-stopped k kill reused
  ok alive-after-stop kill -0 "$a" "$b"
  kill "$a" "$b"
}

cleared() {
  local sid flag
  for n in a b; do has "answer-$n" "stub (off) say-$n" "$(A clear ask -t 10 say-$n)"; done
  sid=$(grep '^ARGV' "$L/clear.log" | head -1 | sed -n 's/.*"--session-id", "\([^"]*\)".*/\1/p')
  has goes-on-without-clear "\"--resume\", \"$sid\"" "$(grep '^ARGV' "$L/clear.log" | sed -n 2p)"
  rc clear 0 A clear clear
  has answer-c 'stub (off) say-c' "$(A clear ask -t 10 say-c)"
  flag=$(grep '^ARGV' "$L/clear.log" | sed -n 3p)
  has new-id '"--session-id"' "$flag"; hasnt no-resume '--resume' "$flag"; hasnt not-the-old-id "$sid" "$flag"
}

memory() {
  need systemd || return
  local K=$R/kernel/procs/ek
  wait_for 8 aos req "$K" eca-kernel queue || return
  ok cap-set aos req "$K" eca-kernel set cap --who each --mem 128M
  line_of mem --eca-kernel "$K"
  has cli-answers 'stub (off) say-on' "$(A mem ask -t 12 'HOG say-on')"
  eq eater-killed-at-128M 'HOG -9 134217728' "$(grep '^HOG' "$L/mem.log")"
}

T() { tmux -L "person-$way" -f /dev/null "$@"; }
shows() { T capture-pane -p -J -S - -t t | grep -q -- "$1"; }
typ() { T send-keys -t t -l -- "$1"; T send-keys -t t Enter; }
boxed() {
  need tmux && need bwrap || return
  local way n
  tmux -L ctl -f /dev/null new-session -d -s c "$W/bin/claude"
  for way in ctl box; do
    T new-session -d -s t -x 200 -y 40 'bash --norc --noprofile'
    if [ $way = ctl ]; then typ 'tmux -L ctl attach; echo over-ctl'; else typ "aos call $R/kernel/procs/box eca open -a; echo over-box"; fi
    wait_for 8 shows 'stub screen ready' || return
    typ "!tmux detach-client -E 'touch $L/ran-$way; touch $W/mark-$way'"
    wait_for 8 test -e "$L/ran-$way"; wait_for 8 shows "^over-$way"
  done
  ok control-marks-outside test -e "$W/mark-ctl"
  ok box-marks-nothing test ! -e "$W/mark-box"
}

burst() { eq each-word-once-in-order '1 True True True 0 True True True True' "$(py "$HERE/eca.py" burst "$H/lib" "$TMPDIR")"; }

sweep() { eq temp-folder-swept "['job', 'link', 'new', 'old'] ['new'] ['f']" "$(py "$HERE/eca.py" sweep "$H/lib" "$TMPDIR")"; }

leave() { eq every-leave-key '8 []' "$(py "$HERE/eca.py" leave "$H/lib")"; }

caps() { eq caps-file-and-old-rows '8G 40G 16G | 8G none True True | False 8G True True 1' "$(py "$HERE/eca.py" caps "$H/lib" "$TMPDIR")"; }

# one tree, all ecas at once, cases side by side, their reports read in order
CASES=(retry burst caps sweep late person yielded kill9 reused
  cleared memory boxed leave)
ECAS=(late person yield kk kl ka reused clear mem box)
tree_up "$W/r"
TMPS=(); for n in "${ECAS[@]}"; do TMPS+=("/tmp/$(sock "$n")"); done
_mine() {   # our tmux servers and temp folders, nothing else
  local s; for s in "$TMPDIR"/tmux-*/*; do [ -S "$s" ] && tmux -S "$s" kill-server 2>/dev/null; done
  rm -rf "${TMPS[@]}"
}
trap '_clean; _mine' EXIT
printf '{"mem":"512M"}' >"$W/mem.json"
printf '{"fs":{"rest":"hidden","ro":["sys","%s"],"rw":["%s"]},"net":"off","env":["PATH","LANG","AOS_HOME"]}' "$W/bin" "$L" >"$W/box.json"
pids=(); k exec --name ek --log k.log "$H/src/eca-kernel" >/dev/null 2>&1 & pids+=($!)
for n in "${ECAS[@]}"; do
  case $n in mem) new "$n" --ns "$W/mem.json";; box) bwrap --ro-bind / / true 2>/dev/null && new "$n" --ns "$W/box.json";; *) new "$n";; esac & pids+=($!)
done
wait "${pids[@]}"
declare -A JOB
for c in "${CASES[@]}"; do (T_REPORT=$W/report.$c; "$c"; : >"$W/done.$c") & JOB[$c]=$!; done
for c in "${CASES[@]}"; do
  begin "$c"; wait "${JOB[$c]}"
  [ ! -e "$W/report.$c" ] || cat "$W/report.$c" >>"$T_REPORT"
  [ -e "$W/done.$c" ] || fail died "the case did not reach its end"
done
finish
