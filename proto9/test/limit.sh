#!/usr/bin/env bash
# limit.sh: the cgroup of a --limit holds what it says: one pool, changed while running, kept over starts, never set where it cannot be.
. "$(dirname "$(realpath "$0")")/lib.sh"
team() { timeout 14 aos req "$R/kernel/procs/team" kernel "$@" </dev/null; }
field() { k ls -j | python3 -I -c 'import json, sys
r = next(j for j in map(json.loads, sys.stdin) if j["id"] == sys.argv[1])
for x in sys.argv[2:]: r = r.get(x, "") if r else ""
print(r)' "$@"; }      # field ID KEY...
cg() {   # cg ID: the cgroup folder of its scope; the unit is noted for the end
  local u; u=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]].get("unit", ""))' "$R/kernel/registry.json" "$1")
  [ -n "$u" ] || return 1; echo "$u" >>"$W/units"
  find /sys/fs/cgroup/user.slice -maxdepth 6 -name "$u"
}
max() { cat "$(cg team)/memory.max"; }
row() { team ls -l | awk -F'\t' -v n="$1" '$1 == n {print $2}'; }
row_is() { [ "$(row "$1")" = "$2" ]; }
eater() {   # eater ID MB: a proc of team that allocates MB only when told (so that exec has answered), then writes <proc>/up
  local p=$R/kernel/procs/team/kernel/procs/$1
  team exec --name "$1" -- "$W/bin/eat" "$2" >/dev/null && wait_for 5 test -s "$p/ready" && kill -USR1 "$(cat "$p/ready")"
}
cat >"$W/bin/eat" <<'PY'
#!/usr/bin/env -S python3 -I
import os, signal, sys
os.chdir(os.environ['AOS_PROC_SELF'])
signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGUSR1])
open('ready', 'w').write(str(os.getpid()))
signal.sigwait([signal.SIGUSR1])
n = int(sys.argv[1]) << 20
b = bytearray(n)
b[::4096] = b'x' * len(range(0, n, 4096))
open('up', 'w').write('up')
signal.pause()
PY
chmod +x "$W/bin/eat"; : >"$W/units"

begin pool
if need systemd; then
  tree_up "$W/r"; TP=$R/kernel/procs/team/kernel/procs
  ok exec k exec --name team --limit mem=160M --limit cpu=2 "$H/src/kernel"
  wait_for 8 team ls
  ok under-a team exec --name a "$STAY"; ok under-b team exec --name b "$STAY"
  wait_for 5 test -s "$TP/a/pids"; wait_for 5 test -s "$TP/b/pids"
  D=$(cg team)
  eq mem-max 167772160 "$(cat "$D/memory.max")"; eq swap-max 0 "$(cat "$D/memory.swap.max")"
  eq cpu-max 2 "$(awk '{print $1 / $2}' "$D/cpu.max")"
  own=$(cat "/proc/$(field team pid)/cgroup")
  has team-in-scope "aos-limit-" "$own"
  for n in a b; do eq "same-cgroup-$n" "$own" "$(cat "/proc/$(tail -n 1 "$TP/$n/pids")/cgroup")"; done
  eq ls-limit "{'mem': '160M', 'cpu': 2}" "$(field team limit)"
  ok ls-used test "$(field team used mem)" -gt 0

  begin set-while-running
  ok raise k set team --limit mem=200M
  eq raised 209715200 "$(max)"
  ok eat eater e1 60; wait_for 8 test -s "$TP/e1/up"
  reg=$(cat "$R/kernel/registry.json")
  rc refused 1 k set team --limit mem=50M
  has says-holds "refused: team holds" "$OUT"; has says-asked "asked 50M" "$OUT"
  eq max-unchanged 209715200 "$(max)"; eq registry-unchanged "$reg" "$(cat "$R/kernel/registry.json")"
  ok cpu-off k set team --limit cpu=
  has cpu-max-gone "max " "$(cat "$(cg team)/cpu.max")"

  begin past-the-max
  tp=$(field team pid); p1=$(cat "$TP/e1/ready")
  ok eat eater e2 180
  wait_for 8 row_is e2 stopped && pass second-killed
  eq first-runs "running $p1" "$(row e1) $(cat "$TP/e1/ready")"
  ok first-alive kill -0 "$p1"
  eq team-same "running $tp" "$(status_of team) $(field team pid)"

  begin kept
  ok kill-team k kill team
  ok start-team k start team
  eq after-start 209715200 "$(max)"
  wait_for 8 team ls
  tp=$(field team pid); kill -9 "$KPID"; wait_for 5 gone "$KPID"
  tree_up "$R"
  eq taken-back "running $tp" "$(status_of team) $(field team pid)"
  ok set-taken-back k set team --limit mem=190M
  eq set-holds 199229440 "$(max)"
  ok all-off k set team --limit ''
  eq no-max max "$(max)"
  ok again k set team --limit mem=180M
  eq again-holds 188743680 "$(max)"

  begin limit-under-limit
  printf '{"mem":"50M"}\n' >"$W/list.json"
  for n in with without; do
    [ "$n" = with ] || ok off k set team --limit ''
    rc "flag-$n" 1 team exec --name in --limit mem=50M "$STAY"; has "flag-says-$n" "is under a limit" "$OUT"
    rc "list-$n" 1 team exec --name in --ns "$W/list.json" "$STAY"; has "list-says-$n" "is under a limit" "$OUT"
  done

  begin list-that-limits
  ok stopped k exec --stopped --name lim --limit mem=100M "$STAY"
  cp "$W/list.json" "$R/kernel/ns.json"
  rc start-refused 1 k start lim
  has names-file "$R/kernel/ns.json" "$OUT"
  rm "$R/kernel/ns.json"
  tree_down

  begin no-systemd
  XDG_RUNTIME_DIR=/nonexistent tree_up "$W/n"
  rc refused 1 k exec --name x --limit mem=100M "$STAY"
  has says-cannot "cannot do it" "$OUT"
  eq no-proc-left "" "$(k ls)"
  ok without-limit k exec --name y "$STAY"
  tree_down

  begin leaves-nothing
  none_left() { ! systemctl --user list-units --all --plain --no-legend 'aos-limit-*' | grep -F -f "$W/units"; }
  ok units-seen test -s "$W/units"
  wait_for 5 none_left && pass no-scope-left
fi
finish
