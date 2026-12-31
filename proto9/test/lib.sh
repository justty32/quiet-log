#!/usr/bin/env bash
# lib.sh: what every topic file sources: cases and checks, trees that are always taken down, agents, the fake llm, waiting for a condition.
# A topic file: `. "$(dirname "$(realpath "$0")")/lib.sh"`, then `begin NAME` + checks for each case, last line `finish`. Only `run` starts it.
# `run` reads the report (CASE, PASS, FAIL, SKIP, DONE lines in $T_REPORT), so a check counts from a subshell or a background job too.
: "${T_REPORT:?start it with ./run FILE}"
HERE=$(dirname "$(realpath "${BASH_SOURCE[0]}")")      # this folder
H=$T_HOME; W=$T_WORK                                   # the installed home; this file's own folder ($HOME is $W/home, empty)
FAKE=$H/lib/llm/fake-llm                               # an llm program without a model: "echo: <words>", "slow S", see its head
STAY=$W/bin/stay                                       # a program that stays alive (stub/stay)
TREES=(); PIDS=(); OUT=; RC=0
mkdir -p "$W/bin"; cp "$HERE/stub/stay" "$STAY"

# ---- cases and checks ----
_say() { local s=${*//$'\n'/ }; printf '%s\n' "${s:0:600}" >>"$T_REPORT"; }      # one line, one write
begin() { _say "CASE $1"; }                            # the case NAME starts (15 s at most); the one before is over
pass() { _say "PASS $1"; }
fail() { _say "FAIL $1${2:+: $2}"; }
skip() { _say "SKIP $1"; }                             # skip REASON: this case is not verified here
ok() { local n=$1; shift; if OUT=$("$@" 2>&1); then pass "$n"; else fail "$n" "exit $? of: $* | $OUT"; fi; }      # ok NAME CMD...: it exits 0
rc() {   # rc NAME CODE CMD...: it exits with exactly CODE; $OUT is what it said (both streams)
  local n=$1 want=$2; shift 2
  OUT=$("$@" 2>&1); RC=$?
  if [ "$RC" = "$want" ]; then pass "$n"; else fail "$n" "want exit $want, got $RC: $* | $OUT"; fi
}
eq() { if [ "$2" = "$3" ]; then pass "$1"; else fail "$1" "want [$2] got [$3]"; fi; }                 # eq NAME WANT GOT
has() { case "$3" in *"$2"*) pass "$1";; *) fail "$1" "no [$2] in [$3]";; esac; }                    # has NAME PART TEXT
hasnt() { case "$3" in *"$2"*) fail "$1" "[$2] is in [$3]";; *) pass "$1";; esac; }                  # say first, with has, that TEXT is there at all
py() {   # py ARGS...: python3 ARGS (a file, or - and a here-document); an exit other than 0 is a failure, its stdout goes on
  local e r; e=$(mktemp "$W/py.XXXXXX"); python3 "$@" 2>"$e"; r=$?
  [ "$r" = 0 ] || fail py "exit $r: ${1##*/} | $(tail -n 3 "$e")"
  rm -f "$e"; return "$r"
}
need() {   # need bwrap|tmux|systemd: `if need bwrap; then ...; fi`; not there: this case is skipped
  case "$1" in
    systemd) systemd-run --user --scope -q true >/dev/null 2>&1;;
    bwrap) bwrap --ro-bind / / true >/dev/null 2>&1;;
    *) command -v "$1" >/dev/null;;
  esac || { skip "needs $1"; return 1; }
}
wait_for() {   # wait_for SECONDS CMD...: until CMD exits 0; not in time: a failure, returns 1
  local s=$1 end=$((${EPOCHREALTIME/./} + $1 * 1000000)); shift
  until "$@" >/dev/null 2>&1 </dev/null; do
    [ "${EPOCHREALTIME/./}" -lt "$end" ] || { fail wait "not in $s s: $*"; return 1; }
    sleep 0.05
  done
}
gone() { local p; for p in "$@"; do [ -n "$p" ] && ! kill -0 "$p" 2>/dev/null || return 1; done; }     # gone PID...; an empty one is not gone
cut_name() {   # cut_name: makes $CUT, `stay` run directly from a file whose name the system cuts (at 15 bytes) in the middle of a character
  CUT=$W/bin/x中文名字行程
  { python3 -I -c 'import sys; print(f"#!{sys.executable} -I")'; tail -n +2 "$HERE/stub/stay"; } >"$CUT"; chmod +x "$CUT"
}
no() { ! "$@"; }                                       # wait_for 5 no test -S "$R/.sock"

# ---- trees and agents ----
_tree() { mkdir -p "$1"; R=$(realpath "$1"); case " ${TREES[*]} " in *" $R "*) ;; *) TREES+=("$R");; esac; }
tree_up() {   # tree_up ROOT: boots it (again, too); sets R (its real path) and KPID (the kernel's pid)
  _tree "$1"; OUT=$(timeout 14 aos-boot "$R" 2>&1 </dev/null) || { fail tree_up "$OUT"; exit 1; }
  KPID=$(tr -d '\n' <"$R/kernel/pid")
}
tree_start() {   # the same, without the up to 5 s aos-boot waits for procs that do not wake: use it when one is not to wake
  _tree "$1"
  timeout 14 aos-boot "$R" >"$W/boot.out" 2>&1 </dev/null &
  wait_for 10 aos req "$R" state || exit 1; KPID=$(tr -d '\n' <"$R/kernel/pid")
}
tree_down() {   # tree_down [ROOT]: stops it; aos-shutdown exits 0 only when nothing under it is left
  local r=${1:-$R} t new=()
  for t in "${TREES[@]}"; do [ "$t" = "$r" ] || new+=("$t"); done
  OUT=$(timeout 14 aos-shutdown "$r" 2>&1 </dev/null) || { fail tree_down "$OUT"; return 1; }
  TREES=("${new[@]}")
}
k() { timeout 14 aos req "$R" kernel "$@" </dev/null; }                                              # k ls -l
ag() { local n=$1; shift; timeout 14 aos req "$R/kernel/procs/$n" agent "$@" </dev/null; }           # ag NAME ask hello
status_of() { k ls -l | awk -F'\t' -v n="$1" '$1 == n {print $2}'; }
is() { [ "$(status_of "$1")" = "$2" ]; }                                                             # wait_for 5 is NAME running
agent_up() {   # agent_up NAME [SRC]: an agent of $R with the fake llm, ready
  OUT=$(k exec --name "$1" --log log "${2:-$H/src/fsm-text}" 2>&1) || { fail agent_up "$OUT"; return 1; }
  wait_for 8 ag "$1" status && { OUT=$(ag "$1" llm set "$FAKE" fake 2>&1) || { fail agent_up "$OUT"; return 1; }; }
}
stay_up() {   # stay_up NAME [flags of kernel exec, e.g. --env STAY_TERM_WAIT=3]: a proc of $R that stays alive; <proc>/pids: its pid, one line a start
  local n=$1; shift
  OUT=$(k exec --name "$n" "$@" "$STAY" 2>&1) || { fail stay_up "$OUT"; return 1; }
  wait_for 5 test -s "$R/kernel/procs/$n/pids"
}
fake_llm() {   # fake_llm: an OpenAI-shaped upstream; sets FAKE_URL (.../v1) and FAKE_LOG (one JSON line a call: path, auth, body)
  FAKE_LOG=$W/fake-llm.jsonl; rm -f "$W/fake-llm.port"
  python3 -I "$HERE/stub/llm.py" "$W/fake-llm.port" "$FAKE_LOG" & PIDS+=($!)
  wait_for 5 test -s "$W/fake-llm.port" && FAKE_URL=http://127.0.0.1:$(cat "$W/fake-llm.port")/v1
}

# ---- the end ----
_clean() {
  local t; for t in "${TREES[@]}"; do timeout 6 aos-shutdown "$t" </dev/null; done
  [ "${#PIDS[@]}" = 0 ] || kill "${PIDS[@]}" 2>/dev/null
}
trap _clean EXIT; trap 'exit 143' TERM INT
finish() { local t; for t in "${TREES[@]}"; do tree_down "$t"; done; _say DONE; exit 0; }
