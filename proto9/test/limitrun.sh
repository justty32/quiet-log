#!/usr/bin/env bash
# limitrun.sh: setting the limit of a running proc: while the system is slow to do it, the kernel goes on answering, and two calls go one after the other.
. "$(dirname "$(realpath "$0")")/lib.sh"

if need systemd; then
  tree_up "$W/r"

  begin slow-system      # while systemctl hangs on one proc's limit, the kernel answers everything else
  cat >"$W/bin/systemctl" <<SH
#!/bin/sh
case "\$*" in *set-property*) if mkdir "$W/hung" 2>/dev/null; then read -r _ <"$W/go"; fi;; esac
exec $(command -v systemctl) "\$@"
SH
  chmod +x "$W/bin/systemctl"; mkfifo "$W/go"
  ok exec k exec --name slow --env "PATH=$W/bin:$PATH" "$H/src/kernel"
  slow() { timeout 14 aos req "$R/kernel/procs/slow" kernel "$@" </dev/null; }
  max_in() { python3 -I -c 'import glob, json, sys
u = json.load(open(sys.argv[1]))["p"]["unit"]
print(open(glob.glob("/sys/fs/cgroup/user.slice/user-*/user@*/*/" + u)[0] + "/memory.max").read().strip())' "$R/kernel/procs/slow/kernel/registry.json"; }
  wait_for 8 slow ls; ok exec-p slow exec --name p --limit mem=100M "$STAY"
  slow set p --limit mem=110M >"$W/set1" 2>&1 & s1=$!
  wait_for 5 test -d "$W/hung" && pass hangs
  slow set p --limit mem=120M >"$W/set2" 2>&1 & s2=$!
  eq ls p "$(timeout 3 aos req "$R/kernel/procs/slow" kernel ls </dev/null)"
  ok exec-other timeout 4 aos req "$R/kernel/procs/slow" kernel exec --name o "$STAY" </dev/null
  ok first-waits kill -0 "$s1"; ok second-waits kill -0 "$s2"
  rc rename-refused 1 slow rename p p2
  echo >"$W/go"
  wait "$s1"; eq first "0" "$?$(cat "$W/set1")"; wait "$s2"; eq second "0" "$?$(cat "$W/set2")"
  eq last-holds 125829120 "$(max_in)"
  ok kill-p slow kill p; ok gone k kill slow
  tree_down
fi
finish
