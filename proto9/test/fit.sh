#!/usr/bin/env bash
# fit.sh: each spec with decl files holds for the live objects it is for and not for one of another kind, a check that hangs is a no, and the test/ checks of the specs pass.
# The tables are in fit/ (spec, TAB, object): kinds.tsv: must fit; not.tsv: must not; tests.tsv: the test/ checks of the spec, run on the object, which they may change.
# The objects are built by fit/tree-*.sh; each file runs in its own shell, after tree-core.sh and beside the others, so it may use only what the core made.
# A new spec needs a row in kinds.tsv and one in not.tsv (and one in tests.tsv, if it has test/*.json). FIT_TEST=REGEX: only the test/ checks of the specs that match.
. "$(dirname "$(realpath "$0")")/lib.sh"
FIT=$HERE/fit; SPEC=$(realpath "$HERE/../spec"); CHECK=$HERE/checker/decl-check
ME=$(getent passwd "$(id -u)" | cut -d: -f6)      # the test/ checks look whether they are under ~/aos/scratch: of the person, not of this run
mkdir -p "$W/env" "$W/cells" "$W/lock"

# ---- for the builders: $P is the folder of the procs, $FAKE the fake llm ----
obj() { printf '%s\t%s\n' "$1" "${2:-$P/$1}" >>"$W/objs"; }                       # obj NAME [PATH]: an object the tables may name
must() { local n=$1; shift; ok "$n: ${*//$W/<work>}" "$@"; }                      # must NAME CMD...: exits 0, or the object is not what it should be
start() { local n=$1; shift; must "$n" k exec --name "$n" "$@"; obj "$n"; }       # start NAME [flags of kernel exec] SOURCE
up() { local n=$1; shift; wait_for 12 aos req "$P/$n" "$@" && pass "$n: up"; }    # up NAME WORD...: until it answers that
agent() { agent_up "$@" && pass "$1: up"; obj "$1"; }                             # agent NAME [SOURCE]: with the fake llm
eca() {   # [SRC=SOURCE] eca NAME CLI [flags of eca-llm]: its llm line is on the CLIs of tree-core.sh, which only fail
  local n=$1 cli=$2; shift 2
  start "$n" --log log "${SRC:-$H/src/eca-claude}"; up "$n" agent status
  must "$n" aos req "$P/$n" agent llm set "$W/cli/eca-llm" "$cli" "$@" --dangerously-skip-permissions
}
plain_src() {   # plain_src FOLDER [META]: the source of an agent like fsm-text without its mail hook and tools, on the fake llm
  mkdir -p "$1/agent"; cp -p "$H/src/fsm-text/.exec" "$H/src/fsm-text/meta.json" "$1/"
  if [ -n "${2:-}" ]; then echo "$2" >"$1/agent/meta.json"; else cp "$H/src/fsm-text/agent/meta.json" "$1/agent/"; fi
  echo '$AOS_HOME/lib/llm/fake-llm --model fake' >"$1/agent/llm"
}
build() {   # build FILE...: runs them, at most 8 at a time; what they export is ours after
  local f
  for f; do
    while [ "$(jobs -rp | wc -l)" -ge $((${T_CORES:-8} < 8 ? T_CORES : 8)) ]; do wait -n; done
    ( . "$f"; export -p >"$W/env/$(basename "$f")" ) &
  done
  wait
  for f; do . <(sed 's/^declare -/&g/' "$W/env/$(basename "$f")"); done      # -g: declare in a function is local, and a test whose variables are not set may pass without a check
}

# ---- cells ----
rows() { cat "$@" | grep -v '^#' | sort -u; }
cell() {   # cell N KIND SPEC OBJECT PATH: the report of the checker, then "exit CODE", in cells/N; says N at its end; a test may change the object, so it has it alone
  local lock=-s env=() more=()
  [ "$2" != test ] || { lock=-x; env=(HOME="$ME"); more=(--test); }
  env "${env[@]}" flock -o "$lock" "$W/lock/$4" "$CHECK" "$5" --spec "$SPEC/$3" "${more[@]}" >"$W/cells/$1" 2>&1 </dev/null
  echo "exit $?" >>"$W/cells/$1"
  echo "$1"
}
pool() { grep -P "$2" "$W/list" | xargs -r -P "$1" -L 1 bash -c 'cell "$@"' _; }      # pool WIDTH REGEX: the cells of the list that match
judge() {   # judge LINE-OF-THE-LIST [again]: a case: is its report as the table says? What only ran out of time is run once more, alone, at the end
  local n kind s o p f code no late
  read -r n kind s o p <<<"$1"; f=$W/cells/$n
  begin "$kind $s $o${2:+ $2}"
  [ -z "${2:-}" ] || cell $1
  code=$(tail -n 1 "$f")
  no=$(awk -F'\t' -v t="$kind" '($1 == "fail" || $1 == "optional" && t == "test") && $3 !~ /^timeout/' "$f")
  late=$(awk -F'\t' '($1 == "fail" || $1 == "optional") && $3 ~ /^timeout/' "$f")
  if [ "$kind" != not ] && [ "$code" = 'exit 0' ] && [ -z "$no" ] && { [ "$kind" = fit ] || [ -z "$late" ]; }; then pass "$kind"
  elif [ "$kind" = not ] && [ "$code" = 'exit 1' ] && grep -q $'\texit ' <<<"$no"; then pass "$kind"
  elif [ -n "$late" ] && [ -z "$no" ] && [ -z "${2:-}" ]; then LATE+=("$1"); pass later
  else
    echo "== $kind $s $o"; cat "$f"
    fail "$kind" "$([ "$kind" = not ] && echo "it fits, or for no reason: $(tail -n 2 "$f")" || echo "$no$late $(tail -n 2 "$f")")"
  fi
}

begin tree-core
tree_up "$W/r"; P=$R/kernel/procs
build "$FIT/tree-core.sh"
begin tree
FIT_TEST=${FIT_TEST:-}
mapfile -t files < <(printf '%s\n' "$FIT"/tree-*.sh | grep -v 'tree-core' | { [ -z "$FIT_TEST" ] && cat || grep 'tree-test-'; })
build "${files[@]}"
[ ! -e "$W/pids" ] || PIDS+=($(cat "$W/pids"))
eq names-once '' "$(cut -f1 "$W/objs" | sort | uniq -d)"

begin tables
declare -A PATHS; while IFS=$'\t' read -r o p; do PATHS[$o]=$p; done <"$W/objs"
{
  rows "$FIT/tests.tsv" | sed 's/^/test\t/'
  [ -n "$FIT_TEST" ] || { rows "$FIT/kinds.tsv" | sed 's/^/fit\t/'; rows "$FIT/not.tsv" | sed 's/^/not\t/'; }
} >"$W/rows"
n=0; while IFS=$'\t' read -r kind s o; do
  [[ -z $FIT_TEST || $s =~ $FIT_TEST ]] || continue
  if [ -n "${PATHS[$o]:-}" ]; then echo "$((++n)) $kind $s $o ${PATHS[$o]}"; else fail "row $kind $s $o" 'no such object'; fi
done <"$W/rows" >"$W/list"
missing() { sort -u | while read -r s; do grep -q " $1 $s " "$W/list" || echo "$s"; done; }      # missing KIND <SPECS: those with no such row
if [ -z "$FIT_TEST" ]; then
  find "$SPEC" \( -name decl -o -name .decl -o -name decl.json -o -name .decl.json \) -prune -printf '%P\n' | sed 's|/[^/]*$||' >"$W/specs"
  eq specs-that-must-fit-something '' "$(missing fit <"$W/specs")"
  eq specs-that-must-refuse-something '' "$(missing not <"$W/specs")"
fi
(cd "$SPEC" && printf '%s\n' $(find . -path '*/test/*.json' -printf '%P\n')) | sed 's|/test/.*||' | grep -E "${FIT_TEST:-.}" >"$W/tested"
eq specs-with-tests-but-no-row '' "$(missing test <"$W/tested")"
for v in AB_ROOT AB2_ROOT AM_MAIN AT2_U KB_CARRIER TL_KERNEL; do ok "$v-is-set" test -S "${!v:-}/.sock"; done

if [ -z "$FIT_TEST" ]; then
  begin checker-timeout
  mkdir "$W/hangs"; echo '{"requires": ["tail -f /dev/null"]}' >"$W/hangs/decl.json"
  rc hangs 1 "$CHECK" "$R" --spec "$W/hangs"
  has hangs-says-timeout $'\ttimeout 2000ms\t' "$OUT"
fi

export -f cell; export W SPEC CHECK ME
LATE=(); judged=0; C=${T_CORES:-16}      # fewer at a time on fewer cores: too many, and what is right runs out of time
mapfile -t LIST <"$W/list"
begin cells; ok rows test -s "$W/list"      # judged as they end; the tests run beside the others
while read -r n; do judge "${LIST[n - 1]}"; judged=$((judged + 1)); done < <(pool $((C < 12 ? (C + 1) / 2 : 6)) '^\d+ test ' & pool $((C < 14 ? C : 14)) '^\d+ (fit|not) ' & wait)
for line in "${LATE[@]}"; do echo "again: $line"; judge "$line" again; done      # nothing else runs now
begin down; eq all-judged "${#LIST[@]}" "$judged"; tree_down
finish
