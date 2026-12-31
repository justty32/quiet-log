#!/bin/sh
# Adds a timer that touches a file after 1 s, checks its listing, and waits for it to fire.
tmp=$(mktemp -d) || { echo "late: mktemp failed" >&2; exit 1; }
name="dp$$"
last=""
bad="dpx$$"
cleanup() {
  for n in "$name" "$last" "$bad"; do
    [ -n "$n" ] && aos req "$AOS_OBJ" agent timer rm "$n" >/dev/null 2>&1
  done
  rm -rf "$tmp"
}
trap cleanup EXIT
trap 'exit 1' INT TERM
fail() { echo "late: $1" >&2; exit 1; }

touch_bin=$(command -v touch) || fail "no touch on PATH"
case $touch_bin in /*) ;; *) fail "touch is not an absolute path: $touch_bin" ;; esac

out=$(aos req "$AOS_OBJ" agent timer add --name "$name" --after 1 -- "$touch_bin" "$tmp/hit") \
  || fail "timer add failed"
last=$(printf '%s\n' "$out" | tail -n 1)
[ "$last" = "$name" ] || fail "add: last stdout line is '$last', expected '$name'"

ls_out=$(aos req "$AOS_OBJ" agent timer ls) || fail "timer ls failed"
line=$(printf '%s\n' "$ls_out" | awk -F'\t' -v n="$name" '$1 == n { print; exit }')
[ -n "$line" ] || fail "ls: no line starting with $name"
printf '%s\n' "$line" | awk -F'\t' '{ exit !(NF == 6) }' \
  || fail "ls: the line does not have 6 TAB-separated fields"
printf '%s\n' "$line" | awk -F'\t' '{ exit !($4 == "once" || $4 == "skip") }' \
  || fail "ls: missed field is not once or skip"

aos req "$AOS_OBJ" agent timer ls -j | grep -F -- "$name" | python3 -c '
import sys, json
ok = False
for l in sys.stdin:
    if isinstance(json.loads(l), dict):
        ok = True
sys.exit(0 if ok else 1)
' || fail "ls -j: no JSON object line for $name"

i=0
while [ ! -e "$tmp/hit" ] && [ "$i" -lt 60 ]; do
  sleep 0.1
  i=$((i + 1))
done
[ -e "$tmp/hit" ] || fail "timer did not fire within 6 s"

mkdir "$tmp/empty" || fail "mkdir failed"
out=$(aos req "$AOS_OBJ" agent timer add --name "$bad" --after 1 -- "$tmp/empty") || fail "add of a folder failed"
case $out in "warning: "*) ;; *) fail "add of a folder: no warning line" ;; esac
[ "$(printf '%s\n' "$out" | tail -n 1)" = "$bad" ] || fail "add of a folder: the last line is not the name"
i=0
while ! aos req "$AOS_OBJ" agent timer ls | awk -F'\t' -v n="$bad" '$1 == n && $5 == "cannot-be-called" { f = 1 } END { exit !f }'; do
  [ "$i" -lt 30 ] || fail "ls: the failed one-time timer is not shown as cannot-be-called"
  sleep 0.1
  i=$((i + 1))
done
aos req "$AOS_OBJ" agent timer rm "$bad" || fail "rm of the failed timer failed"
exit 0
