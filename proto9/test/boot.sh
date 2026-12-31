#!/usr/bin/env bash
# boot.sh: a root comes up once, goes down whole, and comes back as it was: after a kill of its kernel, a bad proc, a new install.
. "$(dirname "$(realpath "$0")")/lib.sh"
P() { echo "$R/kernel/procs/$1"; }
regstatus() { py -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]]["status"])' "$R/kernel/registry.json" "$1"; }
row() {   # row NAME KEY: a value of the proc's row ("-": no such key)
  k ls -j | py -c 'import json, sys
for l in sys.stdin:
    d = json.loads(l)
    if d["id"] == sys.argv[1]: print(d.get(sys.argv[2], "-"))' "$1" "$2"
}
kernels() { pgrep -fc "kernel.* $R\$"; }      # how many kernels live on $R

begin second-kernel-refused      # two on one root would both write its registry
tree_up "$W/r"; first=$KPID
eq one-kernel 1 "$(kernels)"
rc boot-again 0 timeout 12 aos-boot "$R"
has says-up-already 'up already' "$OUT"
rc kernel-itself-refused 3 timeout 5 aos-kernel "$R"      # aos-boot looks first; the lock of the kernel is asked here
eq same-pid "$first" "$(tr -d '\n' <"$R/kernel/pid")"
eq still-one-kernel 1 "$(kernels)"
ok first-answers k ls

begin killed-kernel-takes-back
stay_up s; p=$(cat "$(P s)/pids")
cut_name; ok cut k exec --name cut "$CUT"; wait_for 5 test -s "$(P cut)/pids"; c=$(cat "$(P cut)/pids")
kill -9 "$KPID"; wait_for 5 gone "$KPID"
ok proc-outlives-it kill -0 "$p"
tree_up "$R"
wait_for 5 is s running
eq same-proc "$p" "$(row s pid)"
eq started-once "$p" "$(cat "$(P s)/pids")"
eq cut-name-started-once "$c" "$(cat "$(P cut)/pids")"; eq cut-name-same-proc "$c" "$(row cut pid)"
for q in $(cat "$(P cut)/pids"); do kill "$q"; done; ok rm-cut k rm --kill cut

begin name-cut-in-a-character      # each look into /proc sees such a process, and what is above and below it
py - "$H" "$CUT" "$W/looked" <<'PY' >"$W/looks"
import os, runpy, subprocess, sys
sys.dont_write_bytecode = True
home, cut, mark = sys.argv[1:]
sys.path.insert(0, home + '/lib/base')
import aos_path  # noqa
import aos_kill, kernlimitlate, kernold, plat
nsrun, hook = (runpy.run_path(f'{home}/lib/{p}') for p in ('proc/ns/ns-run', 'agent/eca/eca-a2a/eca-a2a-hook'))
with open('/proc/self/comm', 'wb') as fh: fh.write(os.path.basename(cut).encode()[:15])      # this one too
p = subprocess.Popen([cut, mark], env=dict(os.environ, AOS_PROC_SELF=mark), start_new_session=True)
while not os.path.exists(mark): os.sched_yield()
ls = os.listdir
def no_task(d): return ls('/none' if d.endswith('/task') else d)
os.listdir = no_task      # a system without /proc/<pid>/task/<tid>/children
print('children', p.pid in nsrun['children'](os.getpid()))
os.listdir = ls
print('pid_on', kernold.pid_on(p.pid, mark, 'AOS_PROC_SELF'))
print('procs_under', p.pid in dict(kernold.procs_under(mark)))
print('ancestors', kernold.ancestors(p.pid)[-1] == 1)
print('proc_id', aos_kill.proc_id(p.pid) is not None)
print('procs_below', p.pid in dict(aos_kill.procs_below(os.getpid())))
print('below', p.pid in dict(plat.backend('proc').below(os.getpid())))
def no_rollup(f, *a):
    if f.endswith('/smaps_rollup'): raise PermissionError(f)
    return open(f, *a)
kernlimitlate.open = no_rollup
print('held', kernlimitlate._bytes(p.pid) > 1000000)
sys.stdout.flush()
if os.fork() == 0:
    print('hook', (hook['ancestors']() or [0])[-1] == 1, flush=True)
    os._exit(0)
os.wait()
p.kill()
PY
eq looks 'children pid_on procs_under ancestors proc_id procs_below below held hook ' "$(awk '$2 == "True" {printf "%s ", $1}' "$W/looks")"

begin killed-while-stopping-stays-stopped
stay_up m --env STAY_TERM_WAIT=1.5
(k kill m >"$W/kill.out" 2>&1; echo "rc=$?" >>"$W/kill.out") & killer=$!
wait_for 5 test -e "$(P m)/term"
aos req "$R" ctl stop >/dev/null 2>&1 </dev/null
wait $killer
wait_for 10 gone "$KPID"
has kill-answered rc=0 "$(cat "$W/kill.out")"
eq saved-stopped stopped "$(regstatus m)"
eq the-other-sleeps sleeping "$(regstatus s)"
tree_up "$R"
wait_for 5 is s running
eq not-woken stopped "$(status_of m)"
eq not-started-again 1 "$(wc -l <"$(P m)/pids")"

begin stop-leaves-nothing      # a proc, an agent, a kernel with a proc of its own
agent_up ag
OUT=$(k exec --name in "$H/src/kernel" 2>&1) || fail inner "$OUT"
wait_for 5 test -S "$(P in)/kernel/.sock"
ok inner-proc aos req "$(P in)" kernel exec --name deep "$STAY"
wait_for 5 test -s "$(P in)/kernel/procs/deep/pids"
pids=("$KPID" "$(row s pid)" "$(row ag pid)" "$(row in pid)" "$(cat "$(P in)/kernel/procs/deep/pids")")
ok all-alive kill -0 "${pids[@]}"
tree_down
for i in "${!pids[@]}"; do ok "gone-$i" gone "${pids[i]}"; done

begin one-that-cannot-wake      # it stays sleeping and says why, the others wake, and it wakes when put right
printf '#!/bin/sh\n[ ! -e "%s/broken" ] || exit 1\nexec "%s"\n' "$W" "$STAY" >"$W/bin/picky"; chmod +x "$W/bin/picky"
tree_up "$R"
ok exec-picky k exec --name picky "$W/bin/picky"; ok exec-last k exec --name z-last "$STAY"
wait_for 5 test -s "$(P picky)/pids"; wait_for 5 test -s "$(P z-last)/pids"; wait_for 5 is ag running
tree_down
save=$(P ag)/agent/save.json; cp "$save" "$W/save.good"; : >"$save"; touch "$W/broken"
tree_start "$R"
wait_for 8 is z-last running      # they wake in order: the last one
eq others-woke 'running running' "$(status_of s) $(status_of in)"
eq bad-stay-sleeping 'sleeping sleeping' "$(status_of ag) $(status_of picky)"
has agent-says-which-file "$save" "$(row ag unwoken)"
has picky-says-why 'exit 1' "$(row picky unwoken)"
ok file-left-alone test ! -s "$save"
tree_down
cp "$W/save.good" "$save"; rm "$W/broken"
tree_up "$R"
for n in ag picky z-last; do wait_for 8 is $n running && pass "$n-woke"; done
tree_down

begin new-install-carries-on      # the home is removed and installed again at the same path while the tree is down
cp -a "$H" "$W/h1"
export AOS_HOME=$W/h1 PATH=$W/h1/bin:$PATH; H=$W/h1; FAKE=$H/lib/llm/fake-llm
tree_up "$W/r1"
agent_up a; stay_up s
has ask 'echo: hello' "$(ag a ask hello)"
h=$(ag a history ls); has history hello "$h"
tree_down
rm -r "$W/h1"; cp -a "$T_HOME" "$W/h1"
tree_up "$R"
for n in a s; do wait_for 8 is $n running && pass "$n-woke"; done
wait_for 5 ag a status
eq history-same "$h" "$(ag a history ls)"
has ask-again 'echo: again' "$(ag a ask again)"
finish
