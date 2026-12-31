# tree-proc-portable.sh: agent-port and llm-port (what they keep names targets in $AOS_HOME); port-bad and port-bad-up, which must not fit proc/portable.
T=$H/tool/base/now/.exec
port_agent() {   # port_agent NAME: with a timer and a hook, put to sleep and woken, so save.json and timer/list.json hold what it kept
  agent "$1"
  aos req "$P/$1" agent timer add --name pt-t --after 1h -- "$T" >/dev/null
  aos req "$P/$1" agent hook new_mail add --name pt-h -- "$T" >/dev/null
  k sleep "$1" >/dev/null
  wait_for 10 no test -S "$P/$1/.sock"
  k wake "$1" >/dev/null
  up "$1" agent status
  up "$1" agent timer ls      # the timer proc writes list.json again when it loads
}
port_agent agent-port
must agent-port grep -qF '$AOS_HOME/lib/llm/fake-llm' "$P/agent-port/agent/save.json"
must agent-port grep -qF '$AOS_HOME/tool/base/now/.exec' "$P/agent-port/agent/timer/list.json"
start llm-port "$H/src/llm"
up llm-port llm status
must llm-port aos req "$P/llm-port" llm hook before_call add --name pt-lh -- "$T"
# the ones that must not fit: a link into the home, a relative link out of the proc, a kept target written absolute
start port-bad "$W/src/bare"
start port-bad-up "$W/src/bare"
up port-bad state
up port-bad-up state
ln -s "$H/lib" "$P/port-bad/home-lib"
ln -s ../../../outside "$P/port-bad-up/up"
