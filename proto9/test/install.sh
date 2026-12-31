#!/usr/bin/env bash
# install.sh: an install and its tree work after both are moved, installing and using write nothing into any home, a bad destination is refused.
. "$(dirname "$(realpath "$0")")/lib.sh"
I=$HERE/../install/install
P() { echo "$R/kernel/procs/$1"; }
use() { export AOS_HOME=$1 PATH=$1/bin:/usr/local/bin:/usr/bin:/bin; H=$1; FAKE=$1/lib/llm/fake-llm; }

begin moved-tree-and-install-work      # one agent running, one stopped; both have a timer and a hook that name the install
cp -a "$T_HOME" "$W/h1"; use "$W/h1"
tree_up "$W/t1/r"
for n in a z; do
  agent_up $n
  ok "$n-timer" ag $n timer add --name mv-t --after 1h -- "$AOS_HOME/tool/base/now/.exec"
  ok "$n-hook" ag $n hook new_mail add --name mv-h -- "$AOS_HOME/tool/base/now/.exec"
done
ok stop-z k kill z
wait_for 5 is z stopped
tree_down
ok moved sh -c 'mv "$1/h1" "$1/h2" && mv "$1/t1" "$1/t2"' x "$W"
use "$W/h2"; tree_up "$W/t2/r"
wait_for 8 is a running
has woken-ask 'echo: hello' "$(ag a ask -t 8 hello 2>&1)"
eq z-still-stopped stopped "$(status_of z)"
ok letter-put sh -c 'echo "{\"id\":71,\"from\":\"/x/y\",\"to\":\"$1\",\"title\":\"moved letter\",\"text\":\"b\"}" | "$1/agent/mail/.exec" put' x "$(P z)"
ok start-z k start z
wait_for 8 ag z status
has letter-landed 'moved letter' "$(ag z mail ls 2>&1)"
has timer-names-h2 "$W/h2/tool/base/now" "$(ag z timer ls 2>&1)"
tree_down
ok kept-files-name-the-install grep -qF '$AOS_HOME/' "$R/kernel/registry.json"
rc no-h1-in-kept-files 1 grep -rlF --include=registry.json --include=save.json --include=list.json --include=hooks.json "$W/h1" "$W/t2"
rc links-listed 0 find "$W/t2" "$W/h2" -type l \( -lname "$W/h1/*" -o -lname "$W/t1/*" \)
eq no-link-to-the-old-place '' "$OUT"

begin nothing-written-into-a-home      # the user's HOME stays empty and the install stays as installed, through real use
U=$W/user; D=$W/inst
mkdir -p "$U" "$W/otherpy"
ok install env -i HOME="$U" PATH=/usr/local/bin:/usr/bin:/bin "$I" "$D"
snap() { find "$D" "$U" -printf '%p %y %s %T@\n' | sort; }
before=$(snap)
has listing-is-real "$D/bin/aos-boot " "$before"
# the programs run with a python the install holds no compiled modules for: another version when there is one, else -O
tag() { "$1" -c 'import sys; print(sys.implementation.cache_tag if sys.version_info >= (3, 11) else "")' 2>/dev/null; }
mine=$(tag /usr/bin/python3); other=
for p in /usr/bin/python3.[0-9]* /usr/local/bin/python3.[0-9]* "$(eval echo "~$USER")"/.local/bin/python3.[0-9]*; do
  t=$(tag "$p") && [ -n "$t" ] && [ "$t" != "$mine" ] && { other=$p; break; }
done
use "$D"; export HOME=$U
if [ -n "$other" ]; then ln -s "$other" "$W/otherpy/python3"; export PATH=$D/bin:$W/otherpy:/usr/local/bin:/usr/bin:/bin; else export PYTHONOPTIMIZE=1; fi
tree_up "$W/r"
[ -z "$other" ] || eq kernel-on-the-other-python "$(realpath "$other")" "$(readlink "/proc/$KPID/exe")"
agent_up u
has round 'echo: hello' "$(ag u ask -t 8 hello 2>&1)"
has tool-round 'tool results: 2' "$(ag u ask -t 8 'use now {}' 2>&1)"
ok tools-list ag u tools ls
ok top aos-top -q "$R"
tree_down
eq home-still-empty "$U" "$(find "$U")"
eq nothing-changed '' "$(diff <(echo "$before") <(snap))"
# the comparison can fail: one import by that python without the guard every program has
ok unguarded-import python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import aos_path' "$D/lib/base"
has a-write-is-seen pycache "$(diff <(echo "$before") <(snap))"
unset PYTHONOPTIMIZE; export HOME=$W/home; use "$T_HOME"

begin white-space-refused      # nothing at all is made
mkdir -p "$W/dest"
for how in space:'a b' space-above:'new dir/deep/home'; do
  n=${how%%:*}; before=$(find "$W/dest")
  rc "$n" 2 timeout 10 "$I" "$W/dest/${how#*:}"
  has "$n-says-why" 'white space' "$OUT"
  eq "$n-makes-nothing" "$before" "$(find "$W/dest")"
done
finish
