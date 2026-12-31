# Checks "readings kernel.use/v2" through a kernel below a kernel: tokens counted once, kept after stops and removals; silent, null, zero.
. "$AOS_SPEC/test/kernel-lib.sh"
# The carrier cell keeps the cell short: this file runs only on the plain kernel.
if [[ -n ${KB_CARRIER:-} && $AOS_OBJ == "$KB_CARRIER" ]]; then exit 0; fi

[[ -n ${AOS_HOME:-} ]] || fail "AOS_HOME is not set"
SRC=$AOS_HOME/src/kernel
END=$((SECONDS + 9))      # all waiting together

# script NAME [SPENT]: T/NAME/.exec keeps a record of SPENT tokens in (none without SPENT), then sleeps
script() {
  mkdir -p "$T/$1" || fail "make $1"
  {
    echo '#!/bin/sh'
    if [[ -n ${2:-} ]]; then
      echo 'mkdir -p "$AOS_PROC_SELF/use"'
      printf 'echo %s > "$AOS_PROC_SELF/use/.w.tmp"\n' \
        "'{\"epoch\":\"e1\",\"at\":\"2026-12-29T00:00:00Z\",\"lines\":[{\"what\":\"tokens in\",\"unit\":\"token\",\"spent\":$2}]}'"
      echo 'mv "$AOS_PROC_SELF/use/.w.tmp" "$AOS_PROC_SELF/use/w.json"'
    fi
    echo 'exec sleep 100'
  } > "$T/$1/.exec"
  chmod +x "$T/$1/.exec"
}
script g 100; script b 30; script mute; script unknown null; script zero 0

id=decl-test-$$-use
kc exec --name "$id" "$SRC"; [[ $RC == 0 && $OUT == "$id" ]] || fail "exec the root kernel: $OUT"
K=$AOS_OBJ/kernel/procs/$id
A=$K/kernel/procs/a
sock() { until [[ -S $1/.sock ]]; do ((SECONDS < END)) || fail "$1: no .sock in time"; sleep 0.05; done; }
sock "$K"
in_k() { local t=$1 out; shift; out=$(aos req "$t" kernel "$@" </dev/null) || fail "$t kernel $*: $out"; }
in_k "$K" exec --name a "$SRC"; sock "$A"
# a script opens no .sock, so each exec waits for one a while: all five at once
started=()
run() { aos req "$1" kernel exec --name "$2" "$T/$2" </dev/null >"$T/exec-$2" 2>&1 & started+=("$! $2"); }
run "$A" g
for n in b mute unknown zero; do run "$K" "$n"; done
for s in "${started[@]}"; do
  wait "${s% *}" || fail "exec ${s#* }: $(head -c 300 "$T/exec-${s#* }")"
done

# look: one question in each --by into T/total, T/child, T/proc
look() {
  local by
  for by in total child proc; do
    aos req "$K" readings kernel.use/v2 --what tokens --by "$by" -t 3 </dev/null > "$T/$by" 2>"$T/err" || return 1
  done
}
# good STAGE: the numbers in T/total, T/child, T/proc are those of STAGE
# (all, g-stopped, g-removed, a-stopped, a-restarted, a-removed)
good() {
  python3 -I - "$T" "$K" "$1" <<'PY'
import json
import sys

T, K, stage = sys.argv[1:]
P = K + "/kernel/procs/"


def read(by):
    with open(f"{T}/{by}") as fh:
        return [json.loads(s)["value"] for s in fh]


def check(ok, what):
    if not ok:
        sys.exit(f"{stage}: {what}")


def of(lines, who, part):
    return [v for v in lines if v["who"] == who and v.get("part") == part and v.get("what") == "tokens in"]


total, child, proc = read("total"), read("child"), read("proc")
for by, lines in (("total", total), ("child", child), ("proc", proc)):
    got = sum(v.get("spent") or 0 for v in lines if v.get("what") == "tokens in" and "sum" not in v)
    check(got == 130, f"--by {by}: sum {got}, not 130: {lines}")
check(sum(v.get("spent") == 100 for v in proc) == 1, f"100 is not told once in --by proc: {proc}")
want = [(P + "b", "own", 30), (P + "zero", "own", 0)]
if stage == "a-removed":      # all of a is what K no longer has
    want.append((K, "gone", 100))
    check(not [v for v in child + proc if v["who"].startswith(P + "a")], f"a is still told: {child} {proc}")
    check([v.get("spent") for v in of(total, K, "gone")] == [100], f"--by total: K gone not 100: {total}")
else:
    want.append((P + "a", "own", 0))
    if stage in ("all", "g-stopped"):
        want.append((P + "a", "below", 100))
    else:      # g is removed: all of it is what a no longer has
        want.append((P + "a", "gone", 100))
        check(not sum(v.get("spent") or 0 for v in of(child, P + "a", "below")), f"a below is not 0: {child}")
for who, part, spent in want:
    got = of(child, who, part)
    check(len(got) == 1 and got[0]["spent"] == spent and "lacks" not in got[0], f"{who} {part}: not {spent}: {got}")
got = [v for v in child if v["who"] == P + "mute"]
check(len(got) == 1 and got[0].get("silent") == 1 and not {"used", "spent", "max"} & got[0].keys(), f"silent script: {got}")
got = of(child, P + "unknown", "own")
check(len(got) == 1 and got[0].get("spent", 0) is None and got[0].get("lacks") == 1, f"script writing null: {got}")
PY
}
# until_good STAGE: wait until good
until_good() {
  while true; do
    if look && good "$1" 2>"$T/why"; then return 0; fi
    ((SECONDS < END)) || fail "$(tail -c 900 "$T/why" 2>/dev/null) $(head -c 200 "$T/err" 2>/dev/null)"
    sleep 0.1
  done
}
until_good all
aos req "$K" kernel ls -l </dev/null | awk -F'\t' '$1=="mute" && $2=="running" {f=1} END {exit !f}' || fail "the silent script does not keep running"
in_k "$A" kill g
until_good g-stopped
in_k "$A" rm --kill g
until_good g-removed
in_k "$K" kill a
until_good a-stopped
in_k "$K" start a; sock "$A"
until_good a-restarted
in_k "$K" rm --kill a
until_good a-removed
exit 0
