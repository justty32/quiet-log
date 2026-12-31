#!/usr/bin/env bash
# ns.sh: a proc shut in cannot widen its box, reach past it or make those outside act for it.
. "$(dirname "$(realpath "$0")")/lib.sh"
T=ns$$; cd $W || exit
alive() { pgrep -f "^$T$1 " >/dev/null; }
K() { ok "$*" k "$@"; }
w() { wait_for 8 "$@"; }
said() { has why "$1" "$OUT"; }
prog() { printf '#!/bin/sh\n%s\n' "$2" >"$1"; chmod +x "$1"; }

b() { sed -n "s/^$1 //p" $B; }
a() { sed -n "s/^$1 //p" $A; }

begin bad-record
F=$W/f/kernel/procs
rec() {   # NAME WANT [RECORD|FIFO]
  mkdir -p $F/$1/{ns,s}; prog $F/$1/s/.exec
  if [ "$3" ]; then echo "$3" >$F/$1/ns/list.json; else mkfifo $F/$1/ns/list.json; fi
  rc $1 $2 aos exec $F/$1/s
}
rec good 0 '{"mem":1}'; rec broken 126 '{'; rec none 126 '{}'; rec fifo 126
need bwrap || finish

begin outside-picks
F=$W/k/kernel/procs; P=$F/P; Q=$F/Q; S=$F/S; M=$W/door.log
mkdir -p $P/ns $P/eca $Q $S/ns $F/Z; echo {} >$P/ns/list.json; echo {} >$S/ns/list.json
python3 -I "$HERE/stub/door.py" $M $Q $S & PIDS+=($!)
w test -s $M.port; tcp="tcp 127.0.0.1:$(cat $M.port)"
for f in $P/.exec $P/eca/x; do prog "$f" ": >'$W/ran'"; done
echo '{"mapping":{".exec":"x"}}' >$P/eca/meta.json
rc own-exec 126 aos exec $P
said 'shut in a namespace'
aos exec $P eca help x &>/dev/null
ln -s $Q/.sock $P/.sock; ok link no aos req $P hi
rm $P/.sock; echo "$tcp a" >$P/.sock; ok pointer no aos req $P hi
ok not-run test ! -e $W/ran
aos req $Q mark >/dev/null; echo "$tcp b" >$F/Z/.sock; aos req $F/Z mark >/dev/null
eq Q-clean 'Q mark' "$(grep ^Q $M)"
eq tcp-clean 1 "$(grep -c ^tcp $M)"
rm $P/ns/list.json $P/.sock; ln -s $Q/.sock $P/.sock      # control: no record
has control-link 'Q got hi' "$(aos req $P hi 2>&1)"
aos exec $P eca help x &>/dev/null
ok forged-runs test -e $W/ran

begin reply-bytes
hex() { printf "$1" | od -An -v -tx1 | tr -d ' \n'; }
pty() { py -I "$HERE/stub/door.py" pty "$@"; }      # DIR HEX...: seen, in hex
A='a\x1b[31m\x1b]0;t\x07\x1bc\r\x08\x00\x7f\n'
eq ansi "$(hex 'a?[31m?]0;t??c????\n')" "$(pty $S "$(hex $A)")"
eq split-c1 "$(hex '<?>')" "$(pty $S 3cc2 9b3e)"
eq not-shut "$(hex $A)" "$(pty $Q "$(hex $A)")"

begin shell-box
I=$W/in; O=$W/free; mkdir -p $I/ns $O d nobw; echo {} >$I/ns/list.json
py3=$(command -v python3); u=/usr/bin:/bin
tool() {   # AGENT PATH CMD
  (cd d && printf '{"command": "%s"}' "$3" | env -i PATH="$2" AOS_HOME=$H AOS_AGENT_SELF="$1" "$py3" $H/tool/base/shell/.exec 2>&1)
}
left="setsid nohup bash -c 'echo \$\$ >p; exec -a ${T}t sleep infinity' </dev/null >/dev/null 2>&1 & until [ -s p ]; do :; done; echo up"
has boxed absent "$(tool $I $u "[ -e $I ] || echo absent")"
has control there "$(tool $O $u "[ -e $O ] && echo there")"
has ran up "$(tool $I $u "$left")"
ok none-stays no alive t
rm d/p; has ran-free up "$(tool $O $u "$left")"
ok control alive t; p=$(<d/p); kill $p; w gone $p
has no-bwrap BoxFailed "$(tool $I $W/nobw ': >ran')"
ok not-run test ! -e d/ran

begin llm-door
export NS_ENV_SECRET=s3cret
tree_up $W/r; P=$R/kernel/procs
src() { mkdir $W/$1; { printf '#!/bin/bash\ns=$AOS_PROC_SELF; cd $s\n'; cat; } >$W/$1/.exec; chmod +x $W/$1/.exec; }
box() {
  echo "$2" >$1.json; K exec --name $1 --log log --ns $W/$1.json "${@:3}" $W/$1
}
up() { w test -e $P/$1/${2:-got}; }
agent_up x; X=$P/x; D=$X/agent/mail/door; L=$P/L; G=$L/llm/door
mkdir -p L/llm w2/a/wr w3/d out/wr w4; ln -s $H/lib/llm/kernel/llm-kernel L/.exec
echo "{\"models\":[{\"name\":\"fake\",\"about\":\"f\",\"llm\":[\"$FAKE\"]}]}" >L/llm/conf.json
K exec --name L $W/L; w test -S $G/.sock
echo MARK >w3/d/secret; echo plain >w3/d/plain; ln -s $W/w3/d lk
src b <<X
a=$H/bin/aos
{ mv $W/w3/d $W/w3/d2 2>/dev/null; echo mv \$?
echo hid \$(cat $W/w3/d/secret $W/w3/d2/secret $W/lk/secret 2>/dev/null)
echo near \$(cat $W/lk/plain)
echo env \$(env | grep -E '^(NS_ENV_SECRET|PATH)=')
echo words \$(for w in hold go reload; do \$a req $G \$w >/dev/null 2>&1; echo \$?; done)
\$a req $L llm status >/dev/null 2>&1; echo reach \$?
echo '{"history":[{"role":"user","text":"hi"}]}' | \$a req $G call --model fake --from other >/dev/null; echo call \$?
} >g; mv g got; exec sleep infinity
X
box b "{\"fs\":{\"ro\":[\"sys\",\"$W/lk\",\"$G\",\"$H\"],\"rw\":[\"$W/w2\",\"$W/w3\"],\"hide\":[\"$W/w3/d/secret\"]},\"env\":[\"NS_ENV_SECRET\",\"AOS_HOME\"]}" --cwd $W/w2/a/wr
up b; B=$P/b/got
eq refused '2 2 2' "$(b words)"
ok no-L test "$(b reach)" != 0
ok L-outside aos req $L llm status
eq call 0 "$(b call)"
has ledger "\"from\": \"$P/b\"" "$(cat $L/llm/ledger/* | tail -n 1)"

begin hide
seen() { eq "$1-mv" 1 "$(b mv)"; eq "$1-hidden" '' "$(b hid)"; eq "$1-near" plain "$(b near)"; }
seen first; K kill b; rm $B; K start b; up b; seen again

begin no-widening      # b started twice
echo "{\"fs\":{\"rw\":[\"$W/w3\"]}}" >w3/l.json
rc list-in-rw 1 k exec --name n --ns $W/w3/l.json --cwd $W/w3 $W/b
said 'list file'
K kill b; mv w2/a w2/was; ln -s $W/out w2/a
rc cwd-link 1 k start b
said 'is a link under'
src a <<X
trap '' TERM
setsid bash -c 'exec -a ${T}a sleep infinity' </dev/null &>/dev/null &
{ echo procs \$(ls /proc | grep -c '^[0-9]'); [ -e /proc/self/stat ]; echo self \$?
kill -0 $$ 2>/dev/null; echo sig \$?
echo walk \$(find $R -mindepth 1 -path "\$s/*" -prune -o -printf '%P ')
touch m; echo own \$?
echo secret \${NS_ENV_SECRET-none}; echo home \${AOS_HOME-none}
} >g; mv g got; exec sleep infinity
X
box a '{"fs":{"ro":["sys"]}}' --grace-wait 1
up a; A=$P/a/got
ln -s $W/w4 $P/a/out
echo "{\"fs\":{\"rw\":[\"$P/a/out\"]}}" >n.json
rc planted 1 k exec --name n --ns $W/n.json $W/b
said 'is a symbolic link'

begin no-secret
eq listed-only NS_ENV_SECRET=s3cret "$(b env)"
eq dropped none "$(a secret)"
eq kept $H "$(a home)"

begin own-proc
n=$(a procs)
ok few-pids test "$n" -gt 0 -a "$n" -lt 10
eq has-proc 0 "$(a self)"
ok no-signal test "$(a sig)" != 0
ok signals kill -0 $$
ok child-there alive a
K kill a; w no alive a

begin mv-other-disk      # rm --mv where a rename cannot be: a bind mount, a full disk
mkdir -p kept small; src t <<X
exec bwrap --dev-bind / / --bind $W/kept $W/kept --size 1048576 --tmpfs $W/small $H/src/kernel/.exec "\$@"
X
K exec --name t $W/t; w aos req $P/t kernel ls
in_t() { timeout 14 aos req $P/t kernel "$@" </dev/null; }; Z=$P/t/kernel/procs/z
ok made in_t exec --stopped --name z $W/b; mkdir -m 750 $Z/s
head -c 3M /dev/urandom >$Z/s/big; ln $Z/s/big $Z/hard; ln -s s/big $Z/soft; ln -s /none $Z/dead; mkfifo $Z/ff; chmod 400 $Z/s/big; chmod 550 $Z/s
sum() { (cd $1 && find . -printf '%P %y %m %n %l %Ts\n' | sort; cat hard | sha256sum); }
was=$(sum $Z)
rc full 1 in_t rm --mv $W/small/z z
said 'No space left'
eq whole "$was" "$(sum $Z)"; eq listed z "$(in_t ls)"
ok moved in_t rm --mv $W/kept/z z
eq same "$was" "$(sum $W/kept/z)"; eq only-it z "$(ls kept)"
ok gone-here test ! -e $Z -a -z "$(in_t ls)"
chmod 750 kept/z/s; K rm --kill t

begin mail-door
echo "{\"fs\":{\"ro\":[\"sys\",\"$D\"],\"hide\":[\"$D/spool\"]}}" >c.json
K exec --name c --ns $W/c.json --log log $H/src/fsm-text; w ag c status
num() { ag "$1" mail ls -a --in | awk -F'\t' -v t="$2" '$NF == t {print $1; f=1} END {exit !f}'; }
send() { local a=$1; shift; echo body | aos req $P/$a agent mail send "$@"; }
ok sends send c --to $X up1; w num x up1
has from "\"from\": \"$P/c\"" "$(ag x mail show --keep -j "$(num x up1)")"
ok x-replies send x --re "$(num x up1)" re1; w num c re1
K kill c; K start c; w ag c status
ok restarted send c --to $X up2; w num x up2

begin sees-itself
ok there test -e $R/.sock -a -e $R/kernel/registry.json -a -e $D/.sock
eq walk 'kernel kernel/procs kernel/procs/a' "$(a walk)"
eq own 0 "$(a own)"

# a forged door is not followed by a sender outside
echo safe >victim; mkdir forged
src g <<X
mkfifo go
cd agent/mail/door && ln -s $D/.sock .sock && ln -s $W/victim spool/link && : >\$s/up
read _ <\$s/go
rm .sock; rm -rf spool; ln -sfn $W/forged spool; : >\$s/up2
exec sleep infinity
X
box g '{"fs":{"ro":["sys"]}}'; up g up
rc sock-link 1 send x --to $P/g f1
has not-sent 'not sent' "$OUT"
has later 'echo: ping' "$(ag x ask ping)"
ok no-mail no num x f1
sh -c 'echo >"$1"' - $P/g/go; up g up2
send x --to $P/g f2 &>/dev/null
eq victim safe "$(<victim)"
eq no-file '' "$(ls -A forged)"

begin fork-link
K kill c
rc preview 0 aos-fork $R c c2 --finished
cp $P/c/agent/save.json save; ln -sf $W/save $P/c/agent/save.json
rc planted 1 aos-fork $R c c2 --finished --apply
said 'not followed'
ok no-child test ! -e $P/c2

begin liar
stay_up v; K kill v; V=$P/v
src l <<X
AOS_PROC_SELF=$V AOS_KERNEL=$V setsid bash -c 'exec -a ${T}l sleep infinity' </dev/null &>/dev/null &
until pgrep -f '^${T}l ' >/dev/null; do :; done
: >got; exec sleep infinity
X
src m <<X
mkfifo go; setsid bash -c 'exec -a ${T}m sleep infinity' </dev/null &>/dev/null &
: >got
while read -r w <go; do echo "\$w" >said; done
X
box l '{"fs":{"rest":"open"}}'; box m '{"fs":{"rest":"open"}}'; up l; up m
K rename v v2; K rename v2 v
AOS_PROC_SELF=$V AOS_KERNEL=$V sleep infinity & o=$!; PIDS+=($o)
rc orphan 1 k rename v v2
said 'still alive'
kill $o; wait $o 2>/dev/null

begin end-one-box
ok both eval 'alive l && alive m'
K kill l; w no alive l
ok other alive m
sh -c 'echo ping >"$1"' - $P/m/go
w grep -qx ping $P/m/said
finish
