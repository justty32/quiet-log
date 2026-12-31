# tree-agent-main.sh: agent-hist, an agent with 25 history entries put there by hand, so history ls has something to number, cut and page.
agent agent-hist
for i in $(seq 1 24); do echo "entry $i" | aos req "$P/agent-hist" agent history append >/dev/null; done
printf 'y%.0s' $(seq 300) | aos req "$P/agent-hist" agent history append --role assistant >/dev/null
must agent-hist sh -c '[ "$(aos req "$1" agent history ls -a | grep -c .)" -eq 25 ]' x "$P/agent-hist"
must agent sh -c 'aos req "$1" agent tools ls | grep -q .' x "$P/agent"      # llm.json skips two requires when it has no tools
