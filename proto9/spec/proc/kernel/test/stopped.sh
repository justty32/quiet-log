# Checks stopped exec, copied setup, publication of a staged proc, and rm --mv.
. "$AOS_SPEC/test/kernel-lib.sh"
# The carrier cell keeps the cell short: this file runs only on the plain kernel.
if [[ -n ${KB_CARRIER:-} && $AOS_OBJ == "$KB_CARRIER" ]]; then exit 0; fi

P=$AOS_OBJ/kernel/procs
for id in s1 s2 s3.forking s3 nope; do
  [[ ! -e $P/$id && ! -L $P/$id ]] || fail "test id already in use: $id"
done
child c1
mkdir "$T/wd" || fail "make working folder"

check() {
  local what=$1
  shift
  python3 -I - "$what" "$@" <<'PY' || fail "$what"
import json
import re
import sys

what = sys.argv[1]
row, *before = map(json.loads, sys.argv[2:])
if what == "stopped exec":
    since = row.get("since")
    good = (row.get("kind") == "exec" and row.get("status") == "stopped"
            and isinstance(since, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z", since)
            and not {"pid", "exit", "ran", "by"} & row.keys())
elif what == "copied setup":
    good = row.get("status") == "stopped" and all(row[key] == before[0][key] for key in ("target", "cwd", "log", "env"))
elif what == "staged":
    good = row.get("status") == "stopped" and row.get("staging") is True
elif what == "published":
    good = row.get("status") == "stopped" and "staging" not in row
else:
    sys.exit(f"unknown row check: {what}")
if not good:
    sys.exit(f"{what}: unexpected row {row!r}; previous rows: {before!r}")
PY
}

kc exec --stopped --name s1 --cwd "$T/wd" --log log.txt --env FOO=kept "$T/c1"
[[ $RC == 0 && $OUT == s1 ]] || fail "stopped exec: exit $RC, stdout '$OUT'"
original=$(row s1) || fail "list s1"
check "stopped exec" "$original"

kc exec --stopped --like s1 --name s2
[[ $RC == 0 && $OUT == s2 ]] || fail "exec like s1: exit $RC, stdout '$OUT'"
copied=$(row s2) || fail "list s2"
check "copied setup" "$copied" "$original"

# refused CODE WHAT ARGS...: exec --stopped is refused with that exit code
refused() { local code=$1 what=$2; shift 2; kc exec "$@"; no "$what"; want "$RC" "$code" "$what exit code"; }
refused 2 'like with a target' --stopped --like s1 "$T/c1"
refused 1 'like an unknown proc' --stopped --like nope
refused 2 'staging without stopped' --staging "$T/c1"
refused 1 'cwd inside the original instance' --stopped --like s1 --cwd "$P/s1"

kc exec --stopped --like s1 --staging --name s3.forking
[[ $RC == 0 && $OUT == s3.forking ]] || fail "staged exec: exit $RC, stdout '$OUT'"
staged=$(row s3.forking) || fail "list s3.forking"
check "staged" "$staged"
kc start s3.forking; no "start before publication"
want "$RC" 1 "start before publication exit code"
[[ $OUT == *staging* ]] || fail "start refusal does not name staging: $OUT"
kids="$kids s3"
kc rename s3.forking s3; ok "publish by rename"
published=$(row s3) || fail "list the published proc"
check "published" "$published"
kc start s3; ok "start the published proc"
want "$(status s3)" running "status of the started proc"

# mv_no CODE WHAT ARGS...: rm --mv is refused, and s2 stays as it was
mv_no() { local code=$1 what=$2; shift 2; kc rm "$@"; no "$what"; want "$RC" "$code" "$what exit code"; }
mkdir "$T/there"
echo kept >"$P/s2/mine"
mv_no 1 'rm --mv of a running proc' --mv "$T/s3" s3
mv_no 2 'rm --mv to a relative folder' --mv there/s2 s2
mv_no 2 'rm --mv with --kill' --mv "$T/s2" --kill s2
mv_no 1 'rm --mv to a folder that is there' --mv "$T/there" s2
mv_no 1 'rm --mv into a folder that is not there' --mv "$T/none/s2" s2
mv_no 1 'rm --mv to where instances are' --mv "$P/s4" s2
want "$(row s2)" "$copied" "the row after refused rm --mv"
kc rm --mv "$T/s2" s2; ok "rm --mv"
[[ -z $OUT && $(<"$T/s2/mine") == kept && ! -e $P/s2 ]] || fail "rm --mv: the instance is not at the folder, or still here; stdout '$OUT'"
kc ls; [[ $'\n'$OUT$'\n' != *$'\ns2\n'* ]] || fail "rm --mv: s2 is still on the list"
# s3 has started and written its env: a stopped exec that had run its target, earlier, would have too.
up s3; envfile s3 >/dev/null
[[ ! -e $T/env-s1 && ! -e $T/env-s2 ]] || fail "stopped exec ran its target"
exit 0
