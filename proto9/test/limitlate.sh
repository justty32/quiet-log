#!/usr/bin/env bash
# limitlate.sh: a --limit for a proc that runs without one: all under it come under it as they run, or all stay as they were.
. "$(dirname "$(realpath "$0")")/lib.sh"
team() { timeout 14 aos req "$R/kernel/procs/team" kernel "$@" </dev/null; }
field() { k ls -j | python3 -I -c 'import json, sys
r = next(j for j in map(json.loads, sys.stdin) if j["id"] == sys.argv[1])
for x in sys.argv[2:]: r = r.get(x, "") if r else ""
print(r)' "$@"; }      # field ID KEY...
cat >"$W/map.py" <<'PY'
# map.py ROOT: each process of the tree at ROOT and the last part of its cgroup, a line each
import os, sys
sys.path[:0] = [os.path.join(os.environ['T_HOME'], 'lib', d) for d in ('base', 'proc/ns', 'proc/kernel')]
import aos_path, kernold
for p, _ in kernold.procs_under(sys.argv[1]):
    try:
        print(p, open(f'/proc/{p}/cgroup').read().strip().rsplit('/', 1)[1], open(f'/proc/{p}/comm', errors='replace').read().strip())
    except OSError:
        pass
PY
map() { T_HOME=$H python3 -I "$W/map.py" "$T"; }
outside() { map | grep -v ' aos-limit-'; }      # those of team in no pool; exit 1: none
pool() { find /sys/fs/cgroup/user.slice -maxdepth 6 -name "$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["team"].get("unit", "none"))' "$R/kernel/registry.json")"; }
cat >"$W/bin/cli" <<SH
#!/bin/sh
# an agent's CLI as eca-run starts it, in a scope of its own: outside of the caps this test may run under
export AOS_AGENT_SELF=\$AOS_PROC_SELF
exec systemd-run --user --scope -q --collect -- "$H/bin/aos-eca-run" claude -- "$W/bin/eat" "\$1"
SH
mkdir "$W/few"; ln -s "$(python3 -I -c 'import sys; print(sys.executable)')" "$W/few/python3"
cat >"$W/bin/cli2" <<SH
#!/bin/sh
# the same with no systemd to be found, so without a scope of its own
export AOS_AGENT_SELF=\$AOS_PROC_SELF PATH="$W/few"
exec "$H/bin/aos-eca-run" claude -- "$W/bin/eat" 1
SH
cat >"$W/bin/eat" <<'PY'
#!/usr/bin/env -S python3 -I
# eat MB: on USR1 a child of it takes MB; what ended the child is in <proc>/ate
import os, signal, subprocess, sys
os.chdir(os.environ['AOS_PROC_SELF'])
signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGUSR1])
open('ready', 'w').write(str(os.getpid()))
while True:
    signal.sigwait([signal.SIGUSR1])
    rc = subprocess.run([sys.executable, '-c', f'b = bytearray({sys.argv[1]} << 20); b[::4096] = b"x" * ({sys.argv[1]} << 8)']).returncode
    open('ate', 'a').write(f'{rc}\n')
PY
chmod +x "$W/bin/"*

if need systemd; then
  tree_up "$W/r"; T=$R/kernel/procs/team; TP=$T/kernel/procs
  cut_name; "$CUT" "$W/stray" & PIDS+=($!)      # not of the tree: all of /proc is read all the same
  begin back      # a failure at the last step: the registry cannot be written
  ok exec k exec --name team "$H/src/kernel"; wait_for 8 team ls
  ok a team exec --name a "$STAY"; ok sub team exec --name sub "$H/src/kernel"
  wait_for 8 aos req "$TP/sub" kernel ls; ok b aos req "$TP/sub" kernel exec --name b "$STAY"
  ok cut team exec --name cut "$CUT"; wait_for 5 test -s "$TP/cut/pids"; wait_for 5 test -s "$W/stray"
  ok cli team exec --name cli -- "$W/bin/cli" 300; ok cli2 team exec --name cli2 "$W/bin/cli2"
  wait_for 8 test -s "$TP/cli/ready"; wait_for 8 test -s "$TP/cli2/ready"
  before=$(map); has cli-scope "aos-eca-0-" "$before"; has b-seen "$(tail -n 1 "$TP/sub/kernel/procs/b/pids") " "$before"
  chmod a-w "$R/kernel"; rc refused 1 k set team --limit mem=200M; chmod u+w "$R/kernel"
  has says-why "cannot write the registry" "$OUT"
  eq all-back "$before" "$(map)"; eq no-limit "" "$(field team limit)$(field team uncounted)"

  begin back-from-a-bug      # whatever goes wrong at whatever step, also in what the way back asks
  for at in '_own 2 2' '_put 4 4' '_table 1 999999' 'keep 1 1'; do
    said=$(T_HOME=$H python3 -I "$HERE/stub/late.py" "$T" "$(field team pid)" $at 2>"$W/bug.err"); has "$at: says" "made to fail" "$said"
    has "$at: trace" "Traceback" "$(cat "$W/bug.err")"; eq "$at: all-back" "$before" "$(map)"
  done

  begin others      # what has a limit of its own is named, all at once
  printf '{"cpu":1}\n' >"$W/list.json"
  ok lim aos req "$TP/sub" kernel exec --name lim --limit mem=100M "$STAY"; ok list team exec --name list --ns "$W/list.json" "$STAY"
  rc refused 1 k set team --limit mem=200M; has names-all "list (cpu), sub/lim (mem)" "$OUT"
  ok kill-lim aos req "$TP/sub" kernel kill lim; ok kill-list team kill list
  rc too-little 1 k set team --limit mem=5M; has says-holds "refused: team holds" "$OUT"
  eq all-same "$before" "$(map)"

  begin all-in
  tp=$(field team pid); pids=$(map | cut -d' ' -f1)
  ok set k set team --limit mem=200M --limit cpu=2; has says-cli "note: 1 running CLI had a limit of its own, which is gone: only the limit of team holds now: cli" "$OUT"
  eq none-outside "" "$(outside)"; eq same-processes "$pids" "$(map | cut -d' ' -f1)"
  eq mem-max 209715200 "$(cat "$(pool)/memory.max")"; eq cpu-max 2 "$(awk '{print $1 / $2}' "$(pool)/cpu.max")"
  ok uncounted test "$(field team uncounted mem)" -gt 5000000; ok used test "$(field team used mem)" -lt 200000000
  ok new team exec --name new "$STAY"; eq born-inside "" "$(outside)"

  begin cli-told      # eca-run counts the kills in the pool, whether its CLI had a scope of its own or not
  kill -USR1 "$(cat "$TP/cli/ready")"; wait_for 8 test -s "$TP/cli/ate"; eq killed -9 "$(cat "$TP/cli/ate")"
  for c in cli cli2; do wait_for 5 grep -q '"limit": "200M".*"shared": true' "$TP/$c/eca/mem-kills" && pass "counted-$c"; done

  begin goes-on      # from here as with a limit from the start
  kill -9 "$KPID"; wait_for 5 gone "$KPID"; tree_up "$R"
  eq taken-back "running $tp" "$(status_of team) $(field team pid)"; ok still-uncounted test "$(field team uncounted mem)" -gt 5000000
  ok raise k set team --limit mem=250M; eq raised 262144000 "$(cat "$(pool)/memory.max")"
  ok off k set team --limit ''; eq no-max max "$(cat "$(pool)/memory.max")"
  ok again k set team --limit mem=220M; ok kill k kill team; ok start k start team
  eq after-start "220M " "$(field team limit mem) $(field team uncounted)"
  ok gone k kill team

  begin shut-in
  if need bwrap; then
    printf '{"fs":{"rest":"hidden"}}\n' >"$W/hid.json"
    ok exec k exec --name hid --ns "$W/hid.json" "$H/src/kernel"; T=$R/kernel/procs/hid; hid() { timeout 14 aos req "$T" kernel "$@" </dev/null; }
    wait_for 8 hid ls; ok inner hid exec --name in "$H/src/kernel"
    ok set k set hid --limit mem=150M; eq none-outside "" "$(outside)"; ok inner-in test "$(map | wc -l)" -ge 5
    ok uncounted test "$(field hid uncounted mem)" -gt 5000000; ok used test "$(field hid used mem)" -ge 0
    rc no-limit-inside 1 hid set in --limit mem=50M; has says "is under a limit" "$OUT"
    ok kill k kill hid
  fi
  tree_down

  begin in-a-cli      # the kernel runs in the scope of a CLI: an agent started this tree from its shell
  _tree "$W/r2"; T=$R/kernel/procs/team; TP=$T/kernel/procs; o=aos-eca-t-$$.scope
  ok up timeout 14 systemd-run --user --scope -q --collect --unit="$o" -p MemoryMax=500M -- sh -c 'exec >"$4" 2>&1; "$1" "$2" & exec aos-boot "$3"' - "$STAY" "$W/by" "$R" "$W/by.out" </dev/null
  KPID=$(tr -d '\n' <"$R/kernel/pid"); wait_for 5 test -s "$W/by"; PIDS+=("$(cat "$W/by")")
  ok exec k exec --name team "$H/src/kernel"; wait_for 8 team ls; ok a team exec --name a "$STAY"
  ok cli team exec --name cli -- "$W/bin/cli" 1; wait_for 8 test -s "$TP/cli/ready"
  around() { local p; for p in "$KPID" "$(cat "$W/by")"; do sed 's|.*/||' "/proc/$p/cgroup"; cat "/sys/fs/cgroup$(cut -c4- "/proc/$p/cgroup")/memory.max"; done | tr '\n' ' '; }
  want="$o 524288000 $o 524288000 "; before=$(map); eq outer "$want" "$(around)"; has cli-scope "aos-eca-0-" "$before"
  chmod a-w "$R/kernel"; rc refused 1 k set team --limit mem=200M; chmod u+w "$R/kernel"
  eq all-back "$before" "$(map)"; eq outer-same "$want" "$(around)"
  ok set k set team --limit mem=200M; eq only-its-cli "note: 1 running CLI had a limit of its own, which is gone: only the limit of team holds now: cli" "$OUT"
  eq none-outside "" "$(outside)"; eq outer-stays "$want" "$(around)"
  tree_down
fi
finish
