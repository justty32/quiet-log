# tree-proc-peer.sh: peer, the program folder N/peer of a port, put together by hand: no hub, no model.
agent peer-port
N=$P/peer-port; stub=$N/root/repo-x/main/agent/mail
mkdir -p "$N/peer" "$W/pp-hub" "$stub/spool" "$stub/door/spool"
# a small program and a meta.json mapping, made by the install's own aos_mt (no link into the install)
python3 -c 'import sys; sys.path.insert(0, sys.argv[1] + "/lib/base"); import aos_mt; [aos_mt.place_stub(d, p) for d, p in zip(sys.argv[2::2], sys.argv[3::2])]' \
  "$H" "$N/peer" "$H/lib/peer/peer" "$stub" "$H/lib/agent/mail/mail-exec"
ln -s "$N" "$W/pp-there"
printf '{"self": "pp-here", "addr": "%s/pp-there", "root": "%s", "repo": "%s/pp-hub"}\n' "$W" "$R" "$W" >"$N/peer/conf.json"
obj peer "$N/peer"
must peer aos exec "$N/peer" status
