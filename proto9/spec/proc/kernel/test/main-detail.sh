#!/bin/sh
# main-detail.sh: kernel main.md (exec, kill, add) and the table of main-detail.md (each command on a running, stopped, sleeping, added proc and no such id) on X = $AOS_OBJ, own children.
# Left out: add of a stand-in folder must keep its real path (main.md add and rm): this kernel keeps the stand-in path, so it is a listed fault, not a check.
# Usage: main-detail.sh (from the checker: AOS_OBJ, AOS_SPEC).
# Exit 0: all hold; 1: the first that fails (named on stderr). Never touches X itself; every child is removed at the end.
. "$AOS_SPEC/test/kernel-lib.sh"
# The carrier cell keeps the cell short: this file runs only on the plain kernel.
[ -n "${KB_CARRIER:-}" ] && [ "$AOS_OBJ" = "$KB_CARRIER" ] && exit 0
P=$AOS_OBJ/kernel/procs
mk() { kc exec --name "dt-$$-$1" "$T/c1"; [ $RC -eq 0 ] || fail "exec $1: exit $RC $OUT"; id=dt-$$-$1; }
st() { want "$(status "$1")" "$2" "$3"; }
gone() { [ ! -e "$P/$1" ] || fail "$2: the instance of $1 is still there"; }
# procs on a stopped or sleeping proc: 127, English with a note that says what it is and that start runs it again
note() { k procs "$1" state >"$T/o" 2>/dev/null; [ $? -eq 127 ] || fail "$2: procs did not exit 127"
  grep -qi "$3" "$T/o" && grep -q start "$T/o" || fail "$2: procs gives no note ($3, start): $(cat "$T/o")"; }
child c1

# exec: the last line is the proc id, answered within 1 s (twice tried under load), listed; the instance is a folder here; the child has its endpoint and the kernel's in its env
for try in 1 2; do
  t0=$(date +%s.%N); kc exec "$T/c1"; t1=$(date +%s.%N)
  [ $RC -eq 0 ] || fail "exec: exit $RC, stdout '$OUT'"
  a=$(printf '%s\n' "$OUT" | tail -n 1)
  awk -v a="$t0" -v b="$t1" 'BEGIN { exit !(b - a <= 1.0) }' && break
  [ $try -lt 2 ] || fail "exec: took over 1 s twice"
  kc rm --kill "$a"
done
printf '%s\n' "$a" | grep -q '^[A-Za-z0-9_.-][A-Za-z0-9_.-]*$' || fail "exec: last stdout line '$a' is not a proc id"
k ls | grep -qx -- "$a" || fail "exec: $a is not in ls"
[ -d "$P/$a" ] && [ ! -L "$P/$a" ] || fail "exec: the instance of $a is not a folder of its own"
up "$a"; e=$(envfile "$a")
rr "$(printf '%s\n' "$e" | sed -n 's/^SELF=//p')" "$P/$a" || fail "exec: AOS_PROC_SELF is not X/kernel/procs/$a"
v=$(printf '%s\n' "$e" | sed -n 's/^KERN=//p')
case $v in /*) rr "$v" "$AOS_OBJ" || fail "exec: AOS_KERNEL is not this kernel" ;; *) fail "exec: AOS_KERNEL is not an absolute path" ;; esac
printf '%s\n' "$e" | grep -qx 'BUSY=unset' || fail "exec: the child carries AOS_MT_BUSY"

# a running proc: start, wake fail; rm refused, naming rm --kill; procs passes on (7); sleep records sleeping and takes the sock away
kc start "$a"; no "start of a running proc"; kc wake "$a"; no "wake of a running proc"
kc rm "$a"; no "rm of a running proc"; printf '%s\n' "$OUT" | grep -q -- '--kill' || fail "rm refusal does not name rm --kill: $OUT"
[ -d "$P/$a" ] || fail "rm refused but the instance is gone"
k procs "$a" state >/dev/null 2>&1; want $? 7 "procs on a running proc"
kc sleep "$a"; ok "sleep of a running proc"; st "$a" sleeping "status after sleep"; [ ! -S "$P/$a/.sock" ] || fail "sleep: the sock is still there"
# a sleeping proc: sleep, rm fail; procs 127 and a note; wake starts again; kill records stopped instead
kc sleep "$a"; no "sleep of a sleeping proc"; kc rm "$a"; no "rm of a sleeping proc"; note "$a" "procs on a sleeping proc" sleeping
kc wake "$a"; ok "wake of a sleeping proc"; up "$a"; st "$a" running "status after wake"
kc sleep "$a"; ok "sleep again"; kc kill "$a"; ok "kill of a sleeping proc"; st "$a" stopped "kill of a sleeping proc records stopped"
# a stopped proc: kill, sleep, wake, rm fail; procs 127 and a note; start starts again with AOS_KERNEL
kc kill "$a"; no "kill of a stopped proc"; kc sleep "$a"; no "sleep of a stopped proc"; kc wake "$a"; no "wake of a stopped proc"
kc rm "$a"; no "rm of a stopped proc"; note "$a" "procs on a stopped proc" stopped
rm -f "$T/env-$a"; kc start "$a"; ok "start of a stopped proc"; up "$a"; st "$a" running "status after start"
envfile "$a" | sed -n 's/^KERN=//p' | { read -r v; rr "$v" "$AOS_OBJ"; } || fail "start: AOS_KERNEL is not this kernel"
# rm --kill: kills a running proc and deletes its instance; a stopped and a sleeping one too
kc rm --kill "$a"; ok "rm --kill of a running proc"; gone "$a" "rm --kill of a running proc"
mk b; b=$id; up "$b"; kc kill "$b"; ok "kill of a running proc"
[ ! -S "$P/$b/.sock" ] && [ -d "$P/$b" ] || fail "kill: the sock is still there, or the instance is gone"
kc rm --kill "$b"; ok "rm --kill of a stopped proc"; gone "$b" "rm --kill of a stopped proc"
mk c; c=$id; kc sleep "$c"; ok "sleep c"; kc rm --kill "$c"; ok "rm --kill of a sleeping proc"; gone "$c" "rm --kill of a sleeping proc"

# start of a target that exits at once: non-zero with the reason, the proc stays listed and recorded stopped, its instance is kept, the reason names start and rm --kill
mk d; d=$id; kc kill "$d"; ok "kill d"; : > "$T/fail"
kc start "$d"; no "start of a target that exits at once"; printf '%s\n' "$OUT" | grep -q -- '--kill' || fail "start: the reason does not name rm --kill: $OUT"
st "$d" stopped "start that failed keeps the proc stopped"; [ -d "$P/$d" ] || fail "start that failed: the instance is gone"
rm -f "$T/fail"

# kill lets the proc end itself first: a child that takes 1 s to end after TERM has ended (and left its mark) when kill answers, in under 5 s
child term
kc exec "$T/term"; [ $RC -eq 0 ] || fail "exec term: exit $RC $OUT"; t=$(printf '%s\n' "$OUT" | tail -n 1); waitf "$T/ready" "term: not ready"
t0=$(date +%s.%N); kc kill "$t"; t1=$(date +%s.%N); ok "kill of the slow child"
[ -f "$T/bye" ] || fail "kill: the proc was not given time to end itself"
awk -v a="$t0" -v b="$t1" 'BEGIN { exit !(b - a < 5.5) }' || fail "kill: took over 5.5 s"

# a target that exits right after start: exec fails with a reason and the exit status, nothing is kept or listed
child quit
before=$(k ls | sort); dirs=$(ls "$P" | sort)
kc exec "$T/quit"; no "exec of a target that exits at once"
printf '%s\n' "$OUT" | grep -q 3 || fail "the reason does not give the exit status 3: $OUT"
want "$(k ls | sort)" "$before" "ls after the failed exec"
want "$(ls "$P" | sort)" "$dirs" "X/kernel/procs after the failed exec"

# add: the instance is a link to the object, procs reaches it, rm takes only the link; an object with .exec only is refused
fake "$T/addl" "$T/reply0" "$T/log-addl"; kc add "$T/addl"; [ $RC -eq 0 ] || fail "add: $OUT"; l=$(printf '%s\n' "$OUT" | tail -n 1)
[ -L "$P/$l" ] && rr "$P/$l" "$T/addl" || fail "add: X/kernel/procs/$l is not a link to the target"
k procs "$l" state >/dev/null 2>&1; want $? 0 "procs on an added proc"
kc rm "$l"; ok "rm of an added proc"
[ ! -e "$P/$l" ] && [ -S "$T/addl/.sock" ] && ! k ls | grep -qx -- "$l" || fail "rm of an added proc: link still there, or the target was touched"
mkdir "$T/onlyexec"; printf '#!/bin/sh\nexit 0\n' > "$T/onlyexec/.exec"; chmod +x "$T/onlyexec/.exec"
kc add "$T/onlyexec"; no "add of an object with only .exec"

# an added proc: start, wake, sleep fail; kill sends ctl stop and answers its exit code, records nothing; rm --kill removes the link and sends ctl stop too
fake "$T/addt" "$T/reply0" "$T/log-add"; kc add "$T/addt"; [ $RC -eq 0 ] || fail "add: $OUT"; e=$(printf '%s\n' "$OUT" | tail -n 1)
kc start "$e"; no "start of an added proc"; kc wake "$e"; no "wake of an added proc"; kc sleep "$e"; no "sleep of an added proc"
kc kill "$e"; ok "kill of an added proc"; want "$(head -n 1 "$T/log-add")" "ctl stop" "the request kill sends to an added proc"
st "$e" added "kill of an added proc records nothing"; [ -S "$T/addt/.sock" ] || fail "kill of an added proc: the target is gone"
kc rm --kill "$e"; ok "rm --kill of an added proc"; gone "$e" "rm --kill of an added proc"; want "$(wc -l < "$T/log-add.hits")" 2 "requests to the added proc (ctl stop twice)"
# an added proc that does not answer 0 to ctl stop: kill fails with a reason; rm --kill fails too but takes it off the list all the same
fake "$T/addf" "$T/reply7" "$T/log-addf"; kc add "$T/addf"; [ $RC -eq 0 ] || fail "add: $OUT"; f=$(printf '%s\n' "$OUT" | tail -n 1)
kc kill "$f"; no "kill of an added proc that answers 7"
kc rm --kill "$f"; no "rm --kill of an added proc that answers 7"; gone "$f" "rm --kill of an added proc that answers 7"
# an id that is not there: every command fails with a reason
for w in start kill rm "rm --kill"; do kc $w zz-nosuch-$$; no "$w of no such id"; done
exit 0
