# tree-proc-hookns.sh: hook-proc (a holder with three hooks) and hook-dom, its folder X/holder; agent-hook, the core agent's X/agent; ns-proc and ns-open, two procs shut in.
start hook-proc --log hook.log "$W/src/holder"
up hook-proc holder hook ls
obj hook-dom "$P/hook-proc/holder"
must hook-dom aos req "$P/hook-proc/holder" hook before_go add -- /bin/true
must hook-dom aos req "$P/hook-proc/holder" hook before_go add -b --name gate -- /bin/false
must hook-dom aos req "$P/hook-proc/holder" hook after_go add -- /bin/true
obj agent-hook "$P/agent/agent"
must agent-hook sh -c 'aos req "$1" hook ls | grep -q "^new_mail	1$"' x "$P/agent/agent"
# ns-proc: fs given, net off, ps its own; ns-open: the rest of the files open, so it gets no temp folder
echo '{"fs":{},"net":"off","ps":"own"}' >"$W/ns1.json"
echo '{"mem":"2G","env":["PATH","HOME","AOS_HOME"]}' >"$W/ns2.json"
echo '{"fs":{"rest":"open","hide":["home"]},"net":"off"}' >"$W/ns3.json"
start ns-proc --log ns.log --ns "$W/ns1.json" --ns "$W/ns2.json" "$W/src/bare"
start ns-open --log nso.log --ns "$W/ns3.json" "$W/src/bare"
up ns-proc state
up ns-open state
must ns-proc test -d "$P/ns-proc/ns/tmp"
must ns-open test -f "$P/ns-open/ns/list.json" -a ! -d "$P/ns-open/ns/tmp"
