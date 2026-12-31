#!/usr/bin/env bash
# timer.sh: an agent's timers are kept across a restart, never overwritten when unreadable, run when due and once, and have a proc while needed.
. "$(dirname "$(realpath "$0")")/lib.sh"
P() { echo "$R/kernel/procs/$1"; }
rows() {   # rows NAME: its timers, one a line: name, source, schedule, next
  ag "$1" timer ls -j | py -c 'import json, sys
for r in map(json.loads, sys.stdin): print(r["name"], r["source"], r["schedule"], r["next"])'
}
names() { ag "$1" timer ls | cut -f1 | sort | tr '\n' ' '; }
at_next() { rows s | awk '$1 == "keep" {print $NF}'; }
# a source that carries timers
S=$W/src; T=$S/agent/timer
mkdir -p "$T"; ln -s "$H/lib/agent/agent-src" "$S/.exec"
echo '{"ext": ["agent"]}' >"$S/meta.json"; echo '{"ext": []}' >"$S/agent/meta.json"

begin kept-across-restart
echo '{"keep": {"every": "1h", "run": "/bin/true"}, "tick": {"every": "1h", "run": "/bin/true"}, "rel": {"every": "1h", "run": "/bin/true"}}' >"$T/timers.json"
tree_up "$W/r"
agent_up s "$S"; agent_up p
wait_for 8 ag s timer ls
eq from-source 'keep rel tick ' "$(names s)"
ok add ag s timer add --name mine --every 1h -- /bin/true
ok rm ag s timer rm rel
next=$(at_next); ok had-next test -n "$next"
echo '{"keep": {"every": "1h", "run": "/bin/true"}, "rel": {"every": "1h", "run": "/bin/true"}}' >"$T/timers.json"
k kill s >/dev/null; k start s >/dev/null
wait_for 8 ag s timer ls
eq after 'keep mine ' "$(names s)"
eq same-next "$next" "$(at_next)"
# for the third case: one due soon and a later one, waited for while the next case runs
printf '#!/bin/sh\necho x >>"$1"\n' >"$W/bin/mark"; chmod +x "$W/bin/mark"
ok add-once ag s timer add --name once --after 1 -- "$W/bin/mark" "$W/once"
ok add-later ag s timer add --name later --after 2 -- "$W/bin/mark" "$W/later"

begin unreadable-list-not-started
F=$(P p)/agent/timer/list.json; L=$(P p)/log
ok add ag p timer add --name keep --every 1h -- /bin/true
ok sleep k sleep p
cp "$F" "$W/good"
wake() { k wake p || k start p; }      # asleep: wake; stopped (its last start failed): start
for how in cut-in-half empty; do
  if [ $how = empty ]; then : >"$F"; else head -c $(($(wc -c <"$W/good") / 2)) "$W/good" >"$F"; fi
  cp "$F" "$W/was"; : >"$L"
  wake >/dev/null 2>&1
  ok "$how-says-which" wait_for 8 grep -q "not started: $F: " "$L"
  wait_for 5 no is p running
  ok "$how-not-up" no ag p timer ls
  ok "$how-file-as-it-was" cmp "$F" "$W/was"
done
cp "$W/good" "$F"; wake >/dev/null 2>&1
wait_for 8 ag p timer ls
eq put-back 'keep ' "$(names p)"

begin due-once-and-proc-comes-back
wait_for 6 test -s "$W/later"
eq ran-once 1 "$(wc -l <"$W/once")"
timerproc() { pgrep -f -P "$agent" "timerproc $(P s)( |\$)"; }
other() { local p; p=$(timerproc) && [ "$p" != "$old" ]; }
agent=$(k ls -j | py -c 'import json, sys
print(next(d["pid"] for d in map(json.loads, sys.stdin) if d["id"] == "s"))')
old=$(timerproc); ok has-a-timer-proc test -n "$old"
kill -9 "$old"
wait_for 8 other
wait_for 8 ag s timer ls
eq timers-kept 'keep mine ' "$(names s)"
finish
