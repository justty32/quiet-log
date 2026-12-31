# Checks the words of --limit: on stopped procs what is refused, what is kept, --like, set, and a list that limits; on a running one all or nothing.
. "$AOS_SPEC/test/kernel-lib.sh"
# The carrier cell keeps the cell short: this file runs only on the plain kernel.
if [[ -n ${KB_CARRIER:-} && $AOS_OBJ == "$KB_CARRIER" ]]; then exit 0; fi

P=$AOS_OBJ/kernel/procs
for id in l1 l2 l3 l4 lbad; do
  [[ ! -e $P/$id && ! -L $P/$id ]] || fail "test id already in use: $id"
done
child c1
procs() { kc ls; [ $RC -eq 0 ] || fail "ls: $OUT"; printf '%s\n' "$OUT"; }
# limit ID: the "limit" of that proc in ls -j as one line of JSON (null: no such key); it must have no "used"
limit() {
  row "$1" | python3 -I -c 'import json, sys
r = json.load(sys.stdin)
if "used" in r: sys.exit("a stopped proc has \"used\"")
print(json.dumps(r["limit"], sort_keys=True) if "limit" in r else "none")'
}
limit_is() { local got; got=$(limit "$1") || fail "$3: list $1"; want "$got" "$2" "$3"; }

# bad WHAT ARGS...: exec is refused with exit code 2, the answer names the names there are, and nothing is created
bad() {
  local what=$1; shift
  kc exec "$@"; no "$what"; want "$RC" 2 "$what exit code"
  [[ $OUT == *mem* && $OUT == *cpu* ]] || fail "$what: the answer does not name mem and cpu: $OUT"
  [[ ! -e $P/lbad ]] || fail "$what: an instance was made"
}
n=$(procs)
for word in disk=1 mem mem=0 mem=-1 mem=lots cpu=0; do
  bad "--limit $word" --stopped --name lbad --limit "$word" "$T/c1"
done
bad '--limit mem= on exec' --stopped --name lbad --limit mem= "$T/c1"
bad "--limit '' on exec" --stopped --name lbad --limit '' "$T/c1"
want "$(procs)" "$n" "the procs after all the refused ones"

kc exec --stopped --name l1 --limit mem=1G --limit mem=2G --limit cpu=0.5 "$T/c1"
[[ $RC == 0 && $OUT == l1 ]] || fail "exec with limits: exit $RC, stdout '$OUT'"
limit_is l1 '{"cpu": 0.5, "mem": "2G"}' "the limits of exec, the later of two"
kc exec --stopped --like l1 --name l2
[[ $RC == 0 && $OUT == l2 ]] || fail "exec like l1: exit $RC, stdout '$OUT'"
limit_is l2 '{"cpu": 0.5, "mem": "2G"}' "the limits copied by --like"
kc exec --stopped --like l1 --name l3 --limit cpu=2
[[ $RC == 0 && $OUT == l3 ]] || fail "exec like l1 with --limit: exit $RC, stdout '$OUT'"
limit_is l3 '{"cpu": 2}' "--like with --limit replaces all copied"

kc set l1 --limit mem=; ok "set --limit mem="
limit_is l1 '{"cpu": 0.5}' "after mem is taken away"
kc set l1 --limit ''; ok "set --limit ''"
limit_is l1 none "after all are taken away"
before=$(row l2) || fail "list l2"
kc set l2 --limit disk=1; no "set with an unknown name"; want "$RC" 2 "set with an unknown name exit code"
want "$(row l2)" "$before" "the row after a refused set"

printf '{"mem":"1G"}\n' >"$T/list.json"
kc exec --stopped --name lbad --ns "$T/list.json" --limit cpu=1 "$T/c1"
no "--limit with a list that limits"; want "$RC" 1 "--limit with a list that limits exit code"
[[ $OUT == *"$T/list.json"* ]] || fail "the refusal does not name the list: $OUT"
[[ ! -e $P/lbad ]] || fail "--limit with a list that limits: an instance was made"
kc set l2 --ns "$T/list.json"; no "set --ns of a list that limits on a proc with a limit"
want "$RC" 1 "set --ns of a list that limits exit code"
want "$(row l2)" "$before" "the row after the refused set --ns"

# One that runs with no limit: it comes under one as it runs, or (this system cannot) the answer is 1 and nothing changed.
kc exec --name l4 "$T/c1"; [[ $RC == 0 && $OUT == l4 ]] || fail "exec l4: exit $RC, stdout '$OUT'"
late() { row l4 | python3 -I -c 'import json, sys
r = json.load(sys.stdin)
print(r["status"], r["pid"], json.dumps(r.get("limit")), "uncounted" in r)'; }
before=$(late) || fail "list l4"
[[ $before == "running "*" null False" ]] || fail "l4 before a limit: $before"
kc set l4 --limit mem=2G
if [ $RC -eq 0 ]; then want "$(late)" "${before% null False} {\"mem\": \"2G\"} True" "l4 after a limit came"
else want "$RC" 1 "set --limit on a running proc, exit code"; want "$(late)" "$before" "l4 after a refused limit"; fi
kc kill l4; ok "kill l4"
exit 0
