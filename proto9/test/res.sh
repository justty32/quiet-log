#!/usr/bin/env bash
# res.sh: a resource kernel gives no place twice, gets each place back however its holder ends, and keeps what was declared.
. "$(dirname "$(realpath "$0")")/lib.sh"
RUN=$H/lib/proc/res/res-run; tree_up "$W/r"; N=$R/kernel/procs/n
res() { timeout 10 aos req "$N" res "$@" </dev/null; }
take() { exec aos req "$N" res take "$@" </dev/null; }                               # take ...: in the background, $! is the holder itself
held() { [ "$(res queue | awk -F'\t' -v w="$1" '$6 == w {print $2}')" = "$2" ]; }     # held WHO held|waiting|'' (not in the line)
now() { python3 -I -c 'import json, sys; print(*[(r["name"], r["used"], r["waiting"]) for r in json.load(open(sys.argv[1]))["resources"]])' "$N/res/now.json"; }
now_is() { [ "$(now)" = "$1" ]; }

begin crowd      # ten want two places: never three at once, and all have their turn
ok exec k exec --name n --log log "$H/src/res"; wait_for 8 res status
ok set res set two --max 2; mkdir "$W/in"
for i in 1 2 3 4 5 6 7 8 9 10; do
  "$RUN" "$N" two --from "c$i" -- sh -c 'mkdir "$1/a" 2>/dev/null && d=a || { mkdir "$1/b" && d=b; } || exit 9; aos req "$2" res status >/dev/null; rmdir "$1/$d"' x "$W/in" "$N" </dev/null &
  c[i]=$!
done
for i in "${!c[@]}"; do wait "${c[i]}"; eq "turn-$i" 0 $?; done
wait_for 5 now_is "('two', 0, 0)" && pass all-back

begin killed      # a holder killed outright gives its place back; one of res-run is kept until the command has ended
ok set res set one --max 1
take one --from h & h=$!; PIDS+=($h); wait_for 5 held h held
"$RUN" "$N" one --from r -- "$STAY" "$W/stay.pids" </dev/null & r=$!; wait_for 5 held r waiting
"$RUN" "$N" one --from gone -- true </dev/null & g=$!; wait_for 5 held gone waiting
rc rm-refused 1 res rm one
kill -9 $g; wait_for 5 held gone '' && pass waiter-left
kill -9 $h; wait_for 5 held r held && pass next
wait_for 5 pgrep -f "$STAY $W/stay.pids"; s=$(pgrep -f "$STAY $W/stay.pids" | tail -n 1); PIDS+=($s)
kill -9 $r; wait_for 5 gone $r; rc still-held 1 res take one --from x --nowait
kill -9 $s; wait_for 5 held r '' && pass back

begin again      # stopped and started: what was declared is there, and one that still uses its place is counted
ok hold res hold two; before=$(res ls)
ok stop aos req "$N" ctl stop; wait_for 5 no test -S "$N/.sock"
wait_for 5 no is n running; ok start k start n; wait_for 8 res status
eq declared "$before" "$(res ls)"
take one --from u --again & u=$!; PIDS+=($u); wait_for 5 held u held
rc counted 1 res take one --from x --nowait
kill $u; wait_for 5 held u ''

begin broken      # never started over a kinds.json it cannot read
ok stop aos req "$N" ctl stop; wait_for 5 no test -S "$N/.sock"
wait_for 5 no is n running; echo '{"two": ' >"$N/res/kinds.json"
k start n >/dev/null 2>&1; wait_for 5 grep -q 'kinds.json cannot be read' "$N/log"
eq kept '{"two": ' "$(cat "$N/res/kinds.json")"; ok no-sock no test -S "$N/.sock"
finish
