# Shares the fake-fixture guard, request helpers, and cleanup for the agent tests.
fail() { printf '%s: %s\n' "${0##*/}" "$*" >&2; exit 1; }
x() { timeout --foreground 6s aos req "$AOS_OBJ" "$@"; }
a() { x agent "$@"; }
status_is() { local s; s=$(a status) && [[ ${s%%$'\n'*} == "$1" ]]; }
poll() {
  local i; for ((i=0; i<150; i++)); do "$@" && return 0; sleep .04; done
  return 1
}
line_id() { local id=${1##*$'\n'}; [[ -n $id && $id != *[[:space:]]* ]] || fail "missing id: $1"; printf '%s\n' "$id"; }
equal() { [[ $1 == "$2" ]] || fail "$3: wanted [$2], got [$1]"; }
listen_is() { local reply; reply=$(a listen "$1") || fail "listen $1: $reply"; equal "$reply" "$2" "listen $1"; }
setup() {
  a status >/dev/null 2>&1 || fail 'probe: agent status failed'
  [[ -n $1 ]] || fail 'the AM_* variable naming the fixture of this file is not set'
  [[ $AOS_OBJ == "$1" ]] || exit 0
  status_is idle || fail 'fixture is not idle'
  local h llm
  h=$(a history ls -a -j) && [[ -z $h ]] || fail 'fixture history must be empty'
  llm=$(a llm) || fail 'read fixture llm'
  equal "$llm" '$AOS_HOME/lib/llm/fake-llm --model fake' 'fixture llm'
  tmp=$(mktemp -d "$AM_WORK/decl-test-XXXXXX") || fail mktemp
  tag=decl-test-$$
  ask_pid= hooks=() tools=()
  trap 'cleanup $?' EXIT
  trap 'exit 1' HUP INT TERM
}
cleanup() {   # best effort: the setup() of the next file fails on what is left behind
  local h t failed=$1
  : > "$tmp/release"
  if [[ -n $ask_pid ]]; then wait "$ask_pid" 2>/dev/null || :; fi
  for h in "${hooks[@]}"; do a hook "$h" rm "$tag" >/dev/null 2>&1; done
  a ctl resume >/dev/null 2>&1
  poll clean_history
  for t in "${tools[@]}"; do a tools rm "$t" >/dev/null 2>&1; done
  a llm set '$AOS_HOME/lib/llm/fake-llm' --model fake >/dev/null 2>&1
  x cwd set "$AOS_OBJ" >/dev/null 2>&1
  if ((failed)); then printf 'Fixture evidence kept at %s\n' "$tmp" >&2; else rm -rf -- "$tmp"; fi
}
clean_history() { a ctl cancel >/dev/null 2>&1; status_is idle && a clear >/dev/null 2>&1; }
record_model() {
  a llm set -- "$AM_MODEL" "$AM_FAKE" "$tmp" "$@" >/dev/null || fail 'set recording fake'
}
add_hook() {
  local event=$1; shift
  a hook "$event" add --name "$tag" "$@" >/dev/null || fail "add $event hook"
  hooks+=("$event")
}
add_tool() {
  local name=$1; shift
  a tools add "$@" >/dev/null || fail "add tool $name"
  tools+=("$name")
}
arm() { rm -f -- "$tmp/release" "$tmp/entered"; : > "$tmp/gate"; }
entered() { [[ -e $tmp/entered ]]; }
release() { : > "$tmp/release"; }
