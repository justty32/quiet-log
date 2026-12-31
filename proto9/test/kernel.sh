#!/usr/bin/env bash
# kernel.sh: the kernel tells the truth of a proc and keeps answering; blueprint destroy touches no more than its own.
. "$(dirname "$(realpath "$0")")/lib.sh"
P() { echo "$R/kernel/procs/$1"; }
row() { k ls -j | grep -F "\"id\": \"$1\","; }
runs() { grep -c '' "$(P "$1")/pids"; }      # how often its program was started
pid_of() { tail -n 1 "$(P "$1")/pids"; }
ran() { [ "$(runs "$1")" = "$2" ]; }
script() { cat >"$W/bin/$1"; chmod +x "$W/bin/$1"; }
tree_up "$W/r"

begin set-all-or-nothing-and-kept      # first: reboots a small tree
mkdir -p "$W/cwd"
script probe <<SH
#!/bin/sh
echo "\${PV_K:-none} \${PV_NEW:-none} \$* \$(pwd -P)" >"\$AOS_PROC_SELF/seen"
exec "$STAY"
SH
stay_up p --env PV_A=a1
ok kill k kill p
before=$(row p); has row-there '"PV_A"' "$before"
rc no-list-file 1 k set p --env PV_NEW=1 --ns "$W/none.json"
has says-no-list 'is not a regular file' "$OUT"
rc bad-target 1 k set p --env PV_NEW=1 -- "$W/nothing"
has says-bad-target 'cannot be run' "$OUT"
eq nothing-changed "$before" "$(row p)"
ok set-all k set p --env '' --env PV_K=kept --cwd "$W/cwd" -- "$W/bin/probe" q
before=$(row p); has set-shows '"PV_K"' "$before"
tree_down; tree_up "$R"
eq row-kept-over-boot "$before" "$(row p)"
ok start k start p
wait_for 5 test -s "$(P p)/seen"
eq settings-after-boot "kept none q $W/cwd" "$(cat "$(P p)/seen")"

begin kill-racing-start      # never a live process of a proc called stopped, never two
script quick <<'PY'      # opens .sock: start returns at once
#!/usr/bin/env -S python3 -I
import os, signal, socket
os.chdir(os.environ['AOS_PROC_SELF'])
s = socket.socket(socket.AF_UNIX)
s.bind('.sock'); s.listen(64); signal.pause()
PY
ok exec k exec --name r1 "$W/bin/quick"
tries=$(py - "$H" "$(P r1)" "$R" <<'PY'
import os, sys, threading, time
sys.dont_write_bytecode = True
home, proc, root = sys.argv[1:]
sys.path.insert(0, home + '/lib/base')
import aos_path  # noqa
from aos_req import capture
MARK = f'AOS_PROC_SELF={proc}'.encode()
def req(*a): return capture(root, ['kernel', *a], b'', timeout=10)
def status(): return next((l.split('\t')[1] for l in req('ls', '-l')[1].splitlines() if l.split('\t')[0] == 'r1'), '?')
def live():      # by /proc: counts at once
    got = []
    for d in filter(str.isdigit, os.listdir('/proc')):
        try:
            if MARK in open(f'/proc/{d}/environ', 'rb').read().split(b'\0'):
                got.append(int(d))
        except OSError:
            pass
    return got
def there(p):
    try: return open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError: return False
def until(cond, what):
    end = time.monotonic() + 5
    while not cond():
        time.monotonic() > end and sys.exit('not in time: ' + what)
for n in range(30):
    if status() != 'running':
        req('start', 'r1')
    until(lambda: status() == 'running' and len(live()) == 1, 'running before the try')
    old = live()[0]
    th = threading.Thread(target=req, args=('kill', 'r1'))
    th.start()
    until(lambda: not there(old), 'the old process gone')
    at = time.monotonic() + 0.0005
    while time.monotonic() < at: pass
    req('start', 'r1')
    th.join()
    seen = []
    until(lambda: seen.append((status(), len(live()))) or len(seen) >= 5 and len(set(seen[-5:])) == 1, 'a state that stays')
    good = seen[-1] in (('running', 1), ('stopped', 0))
    print('good' if good else f'try {n}: status={seen[-1][0]} live={seen[-1][1]}')
    if not good:
        for p in live():      # ours; never left behind
            os.kill(p, 9)
        break
PY
)
eq thirty-tries "$(printf 'good\n%.0s' {1..30})" "$tries"

begin kill-takes-descendants      # one in a session of its own; all ignore TERM
script stubborn <<SH
#!/bin/bash
trap '' TERM
echo \$\$ >>"\$AOS_PROC_SELF/pids"
"$STAY" "\$AOS_PROC_SELF/child" &
setsid "$STAY" "\$AOS_PROC_SELF/gkid" &
wait
SH
ok exec k exec --name st --grace-wait 1 "$W/bin/stubborn"
wait_for 5 test -s "$(P st)/child"; wait_for 5 test -s "$(P st)/gkid"
main=$(pid_of st); child=$(cat "$(P st)/child"); gk=$(cat "$(P st)/gkid")
ok all-alive kill -0 "$main" "$child" "$gk"
eq own-session "$gk" "$(ps -o sid= -p "$gk" | tr -d ' ')"
ok killed k kill st
wait_for 5 gone "$main" && pass main-gone; wait_for 5 gone "$child" && pass child-gone
wait_for 5 gone "$gk" && pass other-session-gone

begin killed-or-slept-stays-so
printf '{"restart_waits": [0.2]}\n' >"$R/kernel/conf.json"
mkfifo "$W/gate"
script crash <<SH
#!/bin/bash
echo \$\$ >>"\$AOS_PROC_SELF/pids"
read -r _ <"$W/gate"
exit 3
SH
stay_up kl --end-behavior always
stay_up sl --end-behavior on-failure
ok kill k kill kl
ok sleep k sleep sl
ok exec-crash k exec --name cr --end-behavior on-failure "$W/bin/crash"
ok crash-it timeout 5 bash -c ': >"$1"' - "$W/gate"      # ends after those two
wait_for 5 ran cr 2 && pass restarts-do-happen
eq killed-stays 'stopped 1' "$(status_of kl) $(runs kl)"
eq slept-stays 'sleeping 1' "$(status_of sl) $(runs sl)"

begin destroy-only-its-own      # win: everyone else
ok human k exec --name win "$H/src/human"
wait_for 8 ag win status
S=$W/s; mkdir -p "$S"; K=$(P team)
cat >"$W/team.py" <<'PY'
from aos_blueprint import blueprint, proc, src
b = src('wsrc', base='$AOS_HOME/src/human', system='x\n')
blueprint({'team': proc('$AOS_HOME/src/kernel', procs={'a': proc('$AOS_HOME/src/human'), 'b': proc(b)})})
PY
bp() { python3 -B "$HERE/../tool/blueprint/aos-blueprint" "$1" "$W/team.py" "$R" --src "$S" </dev/null; }
in_team() { timeout 14 aos req "$K" kernel "$@" </dev/null; }
ok build bp build
ok source-made test -d "$S/wsrc"
ok mine in_team exec --name mine "$H/src/human"
wait_for 8 aos req "$K/kernel/procs/mine" agent status
rc destroy-with-mine 1 bp destroy
has says-mine "holds mine" "$OUT"
eq only-mine-left mine "$(in_team ls)"
ok mine-answers aos req "$K/kernel/procs/mine" agent status
ok take-mine-out in_team rm --kill mine
rc destroy 0 bp destroy
ok team-gone test ! -e "$K"
ok source-gone test ! -e "$S/wsrc"
ok others-still-answer ag win status

begin stalled-reader      # last: its rows are big
said=$(py - "$H" "$R" "$STAY" "$W/bin/quick" <<'PY'
import select, socket, sys
sys.dont_write_bytecode = True
home, root, stay, quick = sys.argv[1:]
sys.path.insert(0, home + '/lib/base')
import aos_path  # noqa
from aos_req import argv_line, capture, connect, find
def k(*a): return capture(root, ['kernel', *a], b'', timeout=4)[0]
made = [k('exec', '--stopped', '--name', f'big{i}', '--', stay, 'x' * 100000) for i in range(6)]
s = connect(find(root)[1])
s.sendall(argv_line(['kernel', 'ls', '-j'])); s.shutdown(socket.SHUT_WR)
begun = bool(select.select([s], [], [], 4)[0])
print(made.count(0), begun, k('exec', '--name', 'late', quick), k('kill', 'late'))
s.settimeout(4)
print(sum(map(len, iter(lambda: s.recv(65536), b''))) > 500000)      # that big, and whole
PY
)
eq answers-while-stalled $'6 True 0 0\nTrue' "$said"
finish
