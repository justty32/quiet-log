#!/usr/bin/env bash
# peer.sh: a port is not led out of its working copy by a link in the hub, shows only the listed agents, skips no permission; webchat (no tree).
. "$(dirname "$(realpath "$0")")/lib.sh"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$H/lib/peer:$H/lib/base:$H/lib/webchat GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

begin link-in-hub-stays-inside      # a bare repo in the work folder is the hub
if need git; then
  G="git -C $W/seed -c user.name=t -c user.email=t@t.invalid -c commit.gpgsign=false"
  mkdir -p "$W/victim" "$W/outside" "$W/N/peer" "$W/seed/mail/me"
  echo KEEP >"$W/victim/keep"
  ln -s "$W/victim" "$W/seed/tree"; ln -s "$W/outside" "$W/seed/mail/me/peer"
  ok hub sh -c "git init -q --bare -b main $W/hub.git && $G init -q -b main && $G add -A && $G commit -q -m evil && $G push -q $W/hub.git main"
  printf '{"self": "me", "addr": "%s/peers/peer", "root": "%s/root", "repo": "%s/hub.git"}\n' "$W" "$W" "$W" >"$W/N/peer/conf.json"
  b=20261220T000000Z-000001.json
  ok bundle python3 -c 'import sys, peerwire, peerconf
open(sys.argv[1], "wb").write(peerwire.bundle_bytes("peer", "me", peerconf.stamp(), []))' "$W/outside/$b"
  cat >"$W/link.py" <<'PY'
import os, sys, types
import peerconf, peergit, peerfile, peerwire, peerunload
w, mode = sys.argv[1:]
conf = peerconf.load(w + '/N/peer')
if mode == 'old':     # a clone made before the fix: the hub's links already real in it
    os.makedirs(conf.clone)
    os.symlink(w + '/victim', conf.clone + '/tree')
    os.makedirs(conf.clone + '/mail/me')
    os.symlink(w + '/outside', conf.clone + '/mail/me/peer')
peergit.ready(conf)
path = os.path.join(conf.clone, peerwire.list_path('me'))
try:      # "tree" arrived as a plain file: nothing can be made under it
    os.makedirs(os.path.dirname(path), exist_ok=True)
    peerfile.replace(path, b'{}\n')
except OSError:
    pass
quiet = lambda *a: None
peerunload.unload(types.SimpleNamespace(conf=conf, state={}, log=quiet, count=quiet, tell=quiet, save=quiet))
PY
  for mode in new old; do
    rm -rf "$W/N/peer/repo" "$W/victim/me.json"
    py "$W/link.py" "$W" $mode
    ok "$mode-fetched" test -e "$W/N/peer/repo/tree"
    eq "$mode-victim" keep "$(command ls "$W/victim")"
    eq "$mode-outside" $b "$(command ls "$W/outside")"
    rc "$mode-clone-listed" 0 find "$W/N/peer/repo" -path '*/.git' -prune -o -type l -print
    eq "$mode-no-link-in-clone" '' "$OUT"
  done
fi

begin only-the-listed-are-shown      # plain folders are the root and the port; the port's own agent is the proc p
RT=$W/root; P=$RT/kernel/procs; C=$W/peers/m2/peer/conf.json
for a in a a/kernel/procs/b ab c p; do mkdir -p "$P/$a/agent/mail/door/spool"; done
mkdir -p "$W/peers" "$P/p/peer"; ln -s "$P/p" "$W/peers/m2"
conf() { printf '{"self": "me", "addr": "%s/peers/m2", "root": "%s", "repo": "hub"%s}\n' "$W" "$RT" "$1" >"$C"; }
cat >"$W/served.py" <<'PY'
import os, sys
import peeraddr, peerconf, peersync, peertrip, peerunload, peerwire

w, mode = sys.argv[1:]
folder = w + '/peers/m2/peer'
if mode == 'bad':
    try:
        peerconf.load(folder)
        print('taken')
    except peerconf.ConfError as e:
        print('refused', str(e).startswith(f'{folder}/conf.json: "expose" must be a list'))
    sys.exit()
conf = peerconf.load(folder)
trip, sent = peertrip.Trip(conf), []
if mode == 'list':      # what a sync publishes: peersync's own writing of the list
    peersync._own_list(trip)
    raw, _ = peerwire.read_list(os.path.join(conf.clone, peerwire.list_path('me')))
    print(' '.join(peerwire.parse_list(raw, 'me')[0]))
else:      # letters that come in; the failure letters are written down, not sent (no kernel runs)
    trip.mail = lambda to, title, text, re=None, note='report': sent.append((to, title))
    at = os.path.join(conf.clone, peerwire.mail_dir('me', 'm2'))
    os.makedirs(at)
    letters = [{'id': i, 'from': 'm2/root/x', 'to': 'me/root/' + rel, 'at': peerconf.stamp(), 'title': 't'}
               for i, rel in enumerate(['a', 'a/zz', 'ab', 'late'], 1)]
    bundle = os.path.join(at, '20261224T000000Z-000001.json')
    with open(bundle, 'wb') as f:
        f.write(peerwire.bundle_bytes('m2', 'me', peerconf.stamp(), letters))
    peerunload.unload(trip)
    for to, title in sent:
        print(to == w + '/peers/m2/root/x', title)
    left = lambda a: len([n for n in os.listdir(peeraddr.real_of(w + '/root', a) + '/agent/mail/door/spool') if not n.startswith('.')])
    print('a', left('a'), 'ab', left('ab'))
    print('bundle', os.path.exists(bundle), 'counts', trip.counts.get('bounced'), trip.counts.get('received'))
PY
served() { py "$W/served.py" "$W" "$1"; }
conf '';                              eq no-key p "$(served list)"
conf ", \"expose\": [\"$P/a\"]";      eq only-what-is-listed 'a p' "$(served list)"
n=0
for bad in '"a"' null '[1]'; do
  n=$((n+1)); conf ", \"expose\": $bad"
  eq "bad-value-$n" 'refused True' "$(served bad)"
done
conf ", \"expose\": [\"$P/ab\", \"$P/c\"]"
no='this port takes no letters for that address'
eq letters-in "True not delivered to me/root/a: $no
True not delivered to me/root/a/zz: $no
True not delivered to me/root/late: $no
a 0 ab 1
bundle False counts 3 1" "$(served in)"

begin llm-words-skip-no-permission
rc words 0 py - "$H" <<'PY'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
home = sys.argv[1]
loader = SourceFileLoader('peer_setup', home + '/lib/peer/peer-setup')
setup = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(setup)
for kernel in ('', '/tmp/r/kernel/procs/eca-kernel'):
    words = setup.llm_words(home, '/ports/other', kernel)
    print('rules' if '--allowedTools' in words else 'no rules',
          'SKIPS' if any('skip-permissions' in w or 'bypassPermissions' in w for w in words) else 'asks')
PY
eq never-skips 'rules asks
rules asks' "$OUT"

begin webchat-refuses
got=$(py - <<'PY'
import socket, threading
import aos_path  # noqa: F401
import wcpage
class W:
    token = 'x'
    def t_status(self): return 200, {'ok': True}
    def log(self, s): pass
srv = wcpage.Server(('127.0.0.1', 0), wcpage.make_handler(W()))
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
for name, host, key in (('own', '127.0.0.1', 'X-Aos-Bridge: x\r\n'), ('foreign-host', 'evil.example', 'X-Aos-Bridge: x\r\n'), ('no-key', '127.0.0.1', '')):
    with socket.create_connection(('127.0.0.1', port), timeout=3) as s:
        s.sendall(f'GET /status HTTP/1.1\r\nHost: {host}:{port}\r\n{key}Connection: close\r\n\r\n'.encode())
        print(name, s.recv(200).split(b'\r\n', 1)[0].decode().split()[1])
PY
)
eq webchat 'own 200
foreign-host 403
no-key 403' "$got"
finish
