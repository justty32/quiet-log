#!/usr/bin/env bash
# hook.sh: hooks fail closed: a hooks file that cannot be read stops the start, a blocking hook dies with its proc, shipped hooks import nothing of the agent's.
. "$(dirname "$(realpath "$0")")/lib.sh"

# ---- no tree ----
begin shipped-hooks-import-nothing-from-cwd      # the work folder is the model's: its json.py must not run
X=$W/no-kernel/x; mkdir -p "$X/agent"
EV='{"agent":"'$X'","usage":{"ctx":120000},"tools":1,"letters":[{"n":1,"from":"/a/b","title":"t"}]}'
for h in mail/mail_notify goal/goal_remind attention/talk_to_user attention/mail_to_user compact/compact_auto compact/compact_idle; do
  n=${h##*/}; d=$W/p-$n; mkdir -p "$d"
  for m in json unicodedata; do printf 'open(%s, "a").write("%s\\n")\nraise ImportError("planted")\n' "'$W/marker-$n'" "$m" >"$d/$m.py"; done
  said=$(cd "$d" && printf '%s' "$EV" | timeout 10 "$H/lib/agent/$h" 2>&1)
  [ -s "$X/agent/$n.json" ] && said+=" $X"               # compact_idle says nothing, it keeps a file
  has "$n-reached-the-agent" "$X" "$said"                # it read the event and went on to ask that agent: its python ran
  ok "$n-imported-nothing" test ! -e "$W/marker-$n"
done

begin compact-idle-says-an-old-setting-file      # not read: without the warning the default is taken silently
echo 1000 >"$X/agent/compact_idle_at"; printf '%s' "$EV" | timeout 10 "$H/lib/agent/compact/compact_idle" >/dev/null 2>&1
has warning-names-the-new-file compact_idle_thres "$(cat "$X/agent/compact_idle.json")"

begin letters-of-its-own-name-no-reply      # told how to reply, a model answers its own letter, and that answer is new mail again
D=$W/said; cp -rL "$H/lib" "$W/lib"      # both hooks beside an aos that keeps what is said and names the tools in $D.tools
printf '#!/bin/sh\ncase "$4 $5" in "tools ls") cat "%s.tools";; say*) cat >>"%s";; esac\n' "$D" "$D" >"$W/lib/base/cmd/aos"
OWN='{"n":1,"from":"'$X'","title":"t"}'; OTHER='{"n":2,"from":"/a/b","title":"t"}'
for h in mail_notify mail_gate; do for tools in '' 'mail_show\nmail_send\n'; do
  printf "$tools" >"$D.tools"; w=$h-${tools:+tools}
  for ls in "$OWN" "$OWN,$OTHER"; do
    : >"$D"; printf '{"event":"new_mail","agent":"%s","letters":[%s]}' "$X" "$ls" | AOS_HOOK_EVENT=new_mail timeout 10 "$W/lib/agent/mail/$h" >/dev/null 2>&1
    has "$w-says-how-to-read" 'Read: ' "$(cat "$D")"
    if [ "$ls" = "$OWN" ]; then hasnt "$w-own" Reply "$(cat "$D")"; else has "$w-one-from-another" ' Reply: ' "$(cat "$D")"; fi
  done
done; done

# ---- the llm kernel: a proc with hooks of its own ----
tree_up "$W/r"
begin unreadable-hooks-file-no-start
ok exec k exec --name L --log log.txt "$H/src/llm"
L=$R/kernel/procs/L; f=$L/llm/hooks.json
llm() { timeout 10 aos req "$L" llm "$@" </dev/null; }
wait_for 8 llm hook ls
ok guard-added llm hook before_call add -b --name guard /bin/false
ok kill k kill L
cp "$f" "$W/good.json"
sed 's/}}}/}},}/' "$W/good.json" >"$f"; cp "$f" "$W/bad.json"      # a trailing comma: not JSON
no cmp -s "$W/good.json" "$f" && pass file-is-broken
rc no-start 1 k start L
has names-the-file hooks.json "$OUT$(cat "$L/log.txt")"
eq not-running stopped "$(status_of L)"
ok file-unchanged cmp -s "$W/bad.json" "$f"
cp "$W/good.json" "$f"
ok good-file-starts k start L
wait_for 8 llm hook ls
has guard-is-back guard "$(llm hook ls -a)"

# ---- a blocking hook given by its path in a mount of the tree: the path kept must be the real one ----
begin blocks-after-unmount
if need fusermount3; then
  agent_up m; mkdir "$R/kernel/procs/m/files"; cp /bin/false "$R/kernel/procs/m/files/guard"
  ok mounted timeout 14 aos-mount "$R" "$W/mnt"
  ok guard-added ag m hook before_llm add -b --name guard "$W/mnt/m/@real/files/guard"
  ok unmounted timeout 10 aos-unmount "$W/mnt"
  ok kill k kill m; ok start k start m; wait_for 8 ag m status
  OUT=$(ag m ask -t 8 hello 2>&1); hasnt still-blocks 'echo: hello' "$OUT"; has says-blocked guard "$OUT"
fi

# ---- a blocking hook that does not end by itself, with a child of its own ----
begin blocking-hook-dies-with-kill-and-stop
printf '#!/bin/sh\n"%s" "%s/child" &\necho $$ >>"%s/hook"\nwait\n' "$STAY" "$W" "$W" >"$W/bin/slow"; chmod +x "$W/bin/slow"
agent_up a
ok hook-added ag a hook before_llm add -b -t 600 "$W/bin/slow"
A=$R/kernel/procs/a
for how in kill stop; do
  rm -f "$W/hook" "$W/child"
  timeout 14 aos req "$A" agent ask -t 12 hello >"$W/ask.out" 2>&1 </dev/null & ask=$!
  wait_for 5 test -s "$W/hook"; wait_for 5 test -s "$W/child"
  pids=("$(cat "$W/hook")" "$(cat "$W/child")")
  ok "$how-hook-runs" kill -0 "${pids[@]}"
  if [ $how = kill ]; then ok killed k kill a; else ok stopped timeout 10 aos req "$A" ctl stop; fi
  wait_for 5 gone "${pids[0]}" && pass "$how-hook-gone"
  wait_for 5 gone "${pids[1]}" && pass "$how-hooks-child-gone"
  wait "$ask"
  [ $how = stop ] || { ok start-again k start a; wait_for 8 ag a status; }
done
finish
