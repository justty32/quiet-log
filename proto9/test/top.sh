#!/usr/bin/env bash
# top.sh: aos-top --live: test scores counted, broken score files, old settings, and the screen: bars that keep their places, who used what, the user's colour.
. "$(dirname "$(realpath "$0")")/lib.sh"
PRE='import json, os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["T_HOME"] + "/lib/base")
import aos_path
sys.path.insert(0, os.environ["T_HOME"] + "/lib/proc/top")
'
top_py() { got=$(T_HOME=$H py - "$@" < <(printf '%s' "$PRE"; cat)); }      # top_py ARGS... <<code; sets got

begin scores; S=$W/scores; mkdir -p "$S"
top_py "$S" <<'PY'
import topscore; d = sys.argv[1]
def put(name, rows):
    json.dump(rows, open(os.path.join(d, name), 'w'))
row = lambda what, right, of, **more: dict(what=what, right=right, of=of, **more)
put('a.score.json', [row('most', 28, 30), row('none', 0, 0), row('full', 30, 30), row('zero', 0, 30),
                     row('new', 2, 10, at='2026-02-01T00:00:00Z'), row('new', 9, 10, at='2026-01-01T00:00:00Z'),
                     row('two', 1, 10, who='x'), row('two', 8, 10, who='y')])
put('other.json', [row('unread', 1, 1)])
got = {(r['what'], r['who']): r for r in topscore.records(d)}
for what in ('most', 'none', 'full', 'zero', 'new'):
    r = got[what, 'all']; print(what, r['used'], r['note'], sep='|')
print('two', got['two', 'x']['used'], got['two', 'y']['used'], got['two', 'all']['used'], got['two', 'all']['note'][:8], sep='|')
print('unread', any(w == 'unread' for w, _ in got))
PY
has most 'most|93|28 of 30, really about 79-98%' "$got"
has none 'none|None|not measured' "$got"
has full 'full|100|30 of 30, really about 89-100%' "$got"
has zero 'zero|0|0 of 30, really about 0-' "$got"
has newest 'new|20|2 of 10,' "$got"
has pooled 'two|10|80|45|9 of 20,' "$got"
has only-score-files 'unread False' "$got"

begin broken-scores; B=$W/broken; mkdir -p "$B"
top_py "$B" <<'PY'
import topscore
d = sys.argv[1]
good, bad = {'what': 'good', 'right': 1, 'of': 2}, [{'what': 'a', 'right': 3, 'of': 2}, {'what': 'b', 'right': True, 'of': 2}, {'right': 1, 'of': 2}, 'text']
files = {'not-json': '{nope', 'object': json.dumps(good), 'mixed': json.dumps([good] + bad), 'deep': '[' * 100000 + ']' * 100000, 'missing': None}
for name, text in files.items():
    p = os.path.join(d, name)
    if text is not None:
        open(p, 'w').write(text)
    try:
        got = topscore.records(p)
    except Exception as e:
        print(name, 'raised', repr(e))
        continue
    lost = [r for r in got if r['what'] == 'scores not read']
    one = len(lost) == 1 and lost[0]['note'] != '' and '\n' not in lost[0]['note']
    print(name, one, sorted({r['what'] for r in got} - {'scores not read'}))
PY
for n in not-json object deep missing; do has "$n" "$n True []" "$got"; done
has mixed "mixed True ['good']" "$got"
begin saved-uses
top_py <<'PY'
import topmenu, topuse
old = topmenu.checked({'uses': ['tool'], 'views': {'v': {'uses': ['tool']}}})
print('old', *[{'you', 'score', 'tool'} <= set(u) for u in (old['uses'], old['views']['v']['uses'])])
print('by', topmenu.checked({'by': 'resource'})['by'], 'known', topmenu.checked({'uses': ['tool'], 'known': list(topuse.SOURCES)})['uses'])
PY
has old 'old True True' "$got"
has unticked-stays "by who known ['tool']" "$got"

T() { TMUX_TMPDIR=$W tmux -L "top-$$" -f /dev/null "$@"; }
screen() { T capture-pane -p "$@" -t v; }      # -e: with the colours
shows() { screen | grep -qF -- "$1"; }; hides() { ! shows "$1"; }
show() {   # show FLAGS...: the live view of $R in a new screen; asked again while the old tmux server still ends
  T kill-server 2>/dev/null
  wait_for 5 T new-session -d -s v -x 110 -y 30 "env -u AOS_TOP_SCORES -u AOS_TOP_USER PATH='$PATH' AOS_HOME='$H' XDG_CONFIG_HOME='$W/config' \
    aos-top --live --by who --uses you,other,score $* '$R' 2>'$W/top.err'; exec tail -f /dev/null"
}
att() { timeout 10 aos req "$N" attention "$@"; }
say() { printf '{"title":"%s","text":"please look"}' "$1" | att "${@:2}" --from /demo/quiet-log; }      # say TITLE WORDS...
line() { grep -F -- "$1" <<<"$SEEN"; }

if need tmux; then
  trap 'T kill-server 2>/dev/null; _clean' EXIT
  begin live; tree_up "$W/r"; agent_up user; N=$R/kernel/procs/user
  ok ext timeout 10 aos req "$N" ext add attention </dev/null; wait_for 8 att status </dev/null
  echo '[{"cost":"asks","who":"all","per":"day","max":10,"then":"refuse"},{"cost":"notes","who":"all","per":"day","max":20,"then":"warn"}]' >"$N/attention/limits.json"
  OUT=$(say 'may I' ask 2>&1); eq asked 3 $?
  for i in 1 2 3; do OUT=$(say "note $i" record notify 2>&1) || fail recorded "$OUT"; done
  mkdir -p "$N/use" "$N/res"; echo '{"epoch":"a","at":"2026-01-01T00:00:00.000Z","lines":[{"what":"door: open now","used":3,"max":4,"sum":"same","note":"7 in line"}]}' >"$N/use/door.json"
  echo '{"resources":[{"name":"gpu","unit":"GB"}],"line":[7,{"name":"gpu","from":"bad","since":"x"},{"name":"gpu","from":"mira","state":"held","amount":20,"since":1,"note":"map"},
    {"name":"door","from":"lena","state":"waiting","amount":1,"since":1,"note":"plan"}]}' >"$N/res/now.json"
  echo '[{"what":"triage-model","right":28,"of":30}]' >"$W/t.score.json"
  show --scores "'$W/t.score.json'"; wait_for 8 shows '93%'; SEEN=$(screen)
  has asks '1 of 10, 1 waiting' "$(line 'you: asks today')"
  has notes '3 of 20' "$(line 'you: notes today')"; has own '3 of 4, 7 in line' "$(line 'door: open now')"
  has score '93%, 28 of 30, really about 79-98%' "$(line triage-model)"
  has bar-place 'you: asks today' "$(sed -n 3p <<<"$SEEN")"      # right below CPU and Mem
  eq one-line 1 "$(grep -cE 'demo/quiet-log +- +1( |$)' <<<"$SEEN")"; eq holder 1 "$(grep -cE '^mira +- .* 20 GB gpu [0-9]+d map' <<<"$SEEN")"
  eq waiter 1 "$(grep -cE '^lena +1 .* waits for door [0-9]+d plan' <<<"$SEEN")"; hasnt bad-holder bad "$SEEN"
  SEEN=$(screen -e); has you-colour '35m you: notes today' "$SEEN"
  hasnt no-colour '35m' "$(line triage-model; line demo/quiet-log)"
  echo '{"line' >"$N/res/now.json"; wait_for 12 hides mira || fail left "$(screen)"; shows '3 of 4' || fail broken-now "$(screen)"
  show --by tree --scores "'$W/t.score.json'"; wait_for 8 shows '1 of 10, 1 waiting'; SEEN=$(screen); has tree-bars '3 of 20' "$(line 'you: notes today')"
  T send-keys -t v b; wait_for 3 hides 'you: notes today' || fail fold "$(screen)"
  T send-keys -t v s; wait_for 3 shows '[x] you: notes today'; T send-keys -t v o q; wait_for 3 shows '1 of 10' || fail pick "$(screen)"
  hides 'you: notes today' || fail picked "$(screen)"
  show --by tree; wait_for 8 shows ' user '; eq user-colour 1 "$(screen -e | grep -cP '\[35m(\e\[49m)? +user')"

  begin live-nothing; show --user "'$W/no-such-node'"
  wait_for 8 shows 'Nothing now.'; SEEN=$(screen); has nothing 'Nothing now.' "$SEEN"
  hasnt no-you 'you:' "$SEEN"
fi
finish
