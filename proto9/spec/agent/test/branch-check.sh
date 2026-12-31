# Guards the private fake agent and restores the state changed by the branch declaration tests.
fail() { printf '%s: %s%s\n' "${0##*/}" "$*" "${tmp:+ (fixture evidence: $tmp)}" >&2; exit 1; }
x() { timeout --foreground 5s aos req "$AOS_OBJ" "$@"; }
a() { x agent "$@"; }
eq() { [[ $1 == "$2" ]] || fail "$3: expected [$2], got [$1]"; }
status_idle() { local s; s=$(a status) && [[ ${s%%$'\n'*} == idle ]]; }
mid() { local id=${1##*$'\n'}; [[ $id =~ ^m[0-9]+$ ]] || fail "missing message id: $1"; printf '%s\n' "$id"; }
wait_file() {
  local i; for ((i=0; i<200; i++)); do [[ -e $1 ]] && return 0; sleep .025; done
  fail "did not see $1"
}
one_event() {
  local files=() i folder=${2:-$tmp}
  for ((i=0; i<200; i++)); do
    files=("$folder/$1".*)
    if ((${#files[@]} == 1)); then printf '%s\n' "${files[0]}"; return; fi
    ((${#files[@]} < 2)) || fail "more than one $1 record"
    sleep .025
  done
  fail "did not see $1"
}
add_hook() {
  local event=$1 label=$2 action=$3 name=$tag-$2; shift 3
  hooks+=("$event:$name")
  a hook "$event" add --name "$name" "$@" -- "$AB_HELP" hook "$tmp" "$label" "$event" "$action" >/dev/null || fail "add $event/$label"
}
rm_hook() { a hook "$1" rm "$tag-$2" >/dev/null || fail "rm $1/$2"; }
add_tool() {
  tool=$tag-tool
  a tools add --name "$tool" -- "$AB_HELP" tool "$tmp" >/dev/null || fail 'add fixture tool'
}
set_recording_model() {
  a llm set -- "$AB_HELP" model "$tmp" "$AB_FAKE" >/dev/null || fail 'set recording fake model'
}
clear_rounds() {
  local i; for ((i=0; i<100; i++)); do
    if status_idle && a clear >/dev/null 2>&1; then return 0; fi
    a ctl cancel >/dev/null 2>&1 || :
    sleep .05
  done
  return 1
}
cleanup() {   # best effort: the setup_branch() of the next file fails on what is left behind
  local h
  : > "$tmp/emit-release"
  : > "$tmp/tool-release"
  if [[ -n $bg ]]; then wait "$bg" 2>/dev/null || :; fi
  for h in "${hooks[@]}"; do a hook "${h%%:*}" rm "${h#*:}" >/dev/null 2>&1; done
  if [[ -n $tool ]]; then a tools rm "$tool" >/dev/null 2>&1; fi
  clear_rounds
  a llm set -- '$AOS_HOME/lib/llm/fake-llm' --model fake >/dev/null 2>&1
  a ext rm tools-call >/dev/null 2>&1
  x ext rm eca >/dev/null 2>&1
  if (($1)); then echo "fixture evidence kept at $tmp" >&2; else rm -rf -- "$tmp"; fi
}
setup_branch() {   # setup_branch [AB|AB2]: the prefix names the fixture agent this file works on; on any other agent the file exits 0 after the probe
  a status >/dev/null 2>&1 || fail 'probe: agent status failed'
  local pre=${1:-AB} r w s h
  r=${pre}_ROOT w=${pre}_WORK s=${pre}_SRC h=${pre}_HELP
  [[ -n ${!r:-} ]] || fail "$r, the variable naming the fixture of this file, is not set"
  [[ $AOS_OBJ == "${!r}" ]] || exit 0
  AB_WORK=${!w} AB_SRC=${!s} AB_HELP=${!h}
  [[ $(realpath -e -- "$AOS_OBJ") == "$HOME"/aos/scratch/*/kernel/procs/ab-agent* ]] || fail 'branch agent is not in scratch'
  status_idle || fail 'fixture is not idle'
  local s
  s=$(a history ls -a -j) && [[ -z $s ]] || fail 'fixture history is not empty'
  s=$(a llm) && [[ $s == '$AOS_HOME/lib/llm/fake-llm --model fake' ]] || fail 'unexpected fixture model'
  tmp=$(mktemp -d "$AB_WORK/decl-test-XXXXXX") || fail mktemp
  tag=decl-test-$$
  tool= bg= hooks=()
  shopt -s nullglob
  trap 'cleanup $?' EXIT
  trap 'exit 1' HUP INT TERM
}
