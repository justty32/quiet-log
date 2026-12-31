#!/usr/bin/env python3
"""eca.py: the cases of eca.sh that need no tree: `eca.py retry|burst|sweep|caps <lib> <short dir>` and `eca.py leave <lib>`; each prints its verdicts."""
import heapq, json, os, socket, subprocess, sys, threading, time

sys.dont_write_bytecode = True
L = sys.argv[2]
sys.path.insert(0, L + '/base')
import aos_path  # noqa: E402,F401


def retry():      # an earlier try's words, their turn over, with and without a new one: not put in again
    sys.path[:0] = [L + '/agent/eca', L + '/agent/eca/eca-a2a']
    import ecaa2arun as R
    W = sys.argv[3]

    def case(name, *said):
        X, got = f'{W}/{name}', []
        os.makedirs(X + '/eca')
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(X + '.s'); srv.listen(4)
        def serve():
            while True:
                with srv.accept()[0] as c, c.makefile('rb') as fh:
                    got.extend(json.loads(x)['message']['content'] for x in fh)
        def hook(ev, **more):
            subprocess.run([sys.executable, L + '/agent/eca/eca-a2a/eca-a2a-hook', X], input=json.dumps(dict(more, hook_event_name=ev)), text=True,
                           env=dict(os.environ, CLAUDE_CODE_MESSAGING_SOCKET=X + '.s'), timeout=10, check=True)
        def turn(n):
            while len(got) <= n:
                threading.Event().wait(0.02)
            hook('UserPromptSubmit', prompt=got[n], prompt_id=f'p{n}'); hook('Stop', prompt_id=f'p{n}', last_assistant_message=f'ans {n}')
        run = lambda items: R.run(X, [{'text': t, 'id': i, 'sha': R.last_sha(t)} for i, t in items], 0.3, lambda: True, [i for i, _ in items])
        threading.Thread(target=serve, daemon=True).start()
        hook('SessionStart', source='startup', session_id='s')
        gave_up = run([('m1', 'one')])[0] == 1 and len(got) == 1
        turn(0)      # taken in and answered while no round waits
        if len(said) > 1:
            threading.Thread(target=turn, args=(1,), daemon=True).start()
        ok.append(gave_up); ok.append(run(said) == (0, '\n\n'.join(f'ans {n}' for n in range(len(said)))) and len(got) == len(said))

    ok = []
    case('answered', ('m1', 'one'))
    case('joined', ('m1', 'one'), ('m2', 'two'))
    print(ok)


def burst():      # 240 messages for a CLI that hangs, then works, then answers, and drops what comes too fast as Claude Code does: each goes in once, in order
    sys.path[:0] = [L + '/agent/eca', L + '/agent/eca/eca-a2a']
    import ecaa2a as A, ecaa2apace as P, ecaa2arun as R
    X, N, nap = sys.argv[3] + '/burst', 240, threading.Event().wait
    P.PER_S, P.SETTLE_S, P.LOOK_S, P.PING_S, P.PAUSE_S, R.POLL_S = 250.0, 0.2, 0.02, 0.1, 0.1, 0.01
    os.makedirs(X + '/eca/a2a'); open(X + '/conv', 'w').close()
    srv = socket.socket(socket.AF_UNIX); srv.bind(X + '.s'); srv.listen(9)
    queue, saw, lost, most = [], [], [], [0]
    def inbox():      # its limits: 20 at once (fewer than a portion), 200 a second after that, 50 waiting
        have, at = 20.0, time.monotonic()
        while True:
            with srv.accept()[0] as c, c.makefile('rb') as fh:
                have, at = min(20.0, have + (time.monotonic() - at) * 200), time.monotonic()
                for text in [json.loads(x)['message']['content'] for x in fh]:
                    if have < 1 or len(queue) >= 50:
                        lost.append(text)
                        continue
                    have -= 1; queue.append(text); most[0] = max(most[0], len(queue))
                    with open(X + '/conv', 'a') as out:
                        out.write(json.dumps({'type': 'queue-operation', 'content': text}) + '\n')
    def turns():
        nap(1.0)      # a person's turn, longer than T
        while True:
            now, queue[:] = queue[:], []
            for text in now:
                A.put_event(X, {'ev': 'prompt', 'ack': A.ack_id(text), 'prompt_id': 'p'}); saw.append(text.split('\n')[1])
            A.mark_busy(X, False)
            if now:
                A.put_event(X, {'ev': 'stop', 'text': 'ok'})
            nap(0.02)
    items = [{'text': f'word {n}', 'id': f'm{n}', 'sha': R.last_sha(f'word {n}')} for n in range(N)]
    run = lambda: R.run(X, items, 0.5, lambda: True, ['m'])
    A.put_event(X, {'ev': 'start', 'socket': X + '.s', 'conv': X + '/conv'}); A.mark_busy(X, True)
    t0 = time.monotonic(); rc, why = run()
    print(rc, 'did not take 240 of 240 in and the CLI has not read' in why, '215 of these' in why, time.monotonic() - t0 < 5, end=' ')
    for part in (inbox, turns):
        threading.Thread(target=part, daemon=True).start()
    rc, text = run()
    print(rc, saw == [f'word {n}' for n in range(N)], 0 < len(lost) < N, most[0] <= 50, set(text.split()) == {'ok'})


def sweep():      # the temp folder of an eca, 11 days on: nothing goes while a job is in it; then the old goes, not the new, not what a link points at
    import ecatmp
    d, out, later = sys.argv[3] + '/swept', sys.argv[3] + '/mine', time.time() + 11 * 86400
    os.makedirs(d + '/job/a'); os.mkdir(out)
    for f in (out + '/f', d + '/old', d + '/new', d + '/job/a/f'):
        open(f, 'w').close()
    os.symlink(out, d + '/link'); os.utime(d + '/new', (later, later))
    with subprocess.Popen(['cat'], stdin=subprocess.PIPE, cwd=d + '/job') as job:
        ecatmp.sweep(d, later)
        print(sorted(os.listdir(d)), end=' ')
        job.stdin.close()
    ecatmp.sweep(d, later)
    print(os.listdir(d), os.listdir(out))


def leave():      # one row a kind of leave key, and a screen that answers with things that look like keys
    from ecatty import LeaveKeys
    clock = [1000.0]
    time.monotonic = lambda: clock[0]      # ecatty's clock: nothing here sleeps
    def left(*chunks, key='C-]'):
        k = LeaveKeys(key)
        return any(k.feed(c)[1] for c in chunks)
    def hostile():
        """Ctrl-] d every 3 s on a screen that keeps asking the terminal for answers that look like keys -> left by the 5th try."""
        k, t0 = LeaveKeys(), clock[0] + 1
        todo = sorted([(t0 + i * 3 + at, b) for i in range(5) for at, b in ((0, b'\x1d'), (0.15, b'd'))] + [(t0 + i * 0.02, b'') for i in range(750)])
        while todo:
            clock[0], b = heapq.heappop(todo)
            if not b and clock[0] >= k.hold:      # the screen's question went out; the answer is back 0.05 s later
                heapq.heappush(todo, (clock[0] + 0.05, b'PuTTY'))
            elif b and k.feed(b)[1]:
                return True
        return False
    rows = {'plain': left(b'\x1d', b'd'), 'csi-u': left(b'\x1b[93;5u', b'd'), 'modify-other-keys': left(b'\x1b[27;5;93~', b'\x1b[27;1;100~'),
            '8-bit': left(b'\xc2\x9b93;5u\xc2\x9b100u'), 'win32': left(b'\x1b[221;27;29;1;8;1_\x1b[221;27;29;0;8;1_\x1b[68;32;100;1;0;1_'),
            'own-key': left(b'\x01d', key='C-a'), 'no-d-no-leave': not left(b'\x1d', b'x'), 'hostile-screen': hostile()}
    print(len(rows), [n for n, good in rows.items() if not good])


def caps():      # caps.json: read, a bad one, and old memory rows in limits.json: in every case the other limits go on judging
    sys.path[:0] = [L + '/agent/eca', L + '/agent/eca/kernel']
    import ecakcap as C, ecakjudge as J, ecaklimit as T, ecakmem as M, ecaktotal as S
    K, G, row = sys.argv[3], sys.argv[3] + '/eca-kernel', {'cost': 'running', 'who': 'all', 'per': 'now', 'max': 1, 'then': 'refuse'}
    os.makedirs(G, exist_ok=True)
    def put(name, doc):
        with open(f'{G}/{name}', 'w') as f:
            json.dump(doc, f)
    def judged():      # a second caller, on the table as it is now
        e = {'n': 2, 'frm': 'b', 'cli': 'claude', 'how': 'turn', 'mem': None, 'cpu': None}
        return J.judge(T.Limits(G).table(), e, [dict(e, n=1, frm='a')])
    mems = lambda frm: M.mem_limit(K, frm)[1]
    allof = lambda: C.cap(C.Caps(G).caps()[0], C.ALL)[1]
    put('caps.json', {'each': {'mem': '8G'}, 'all': {'mem': '40G'}, '/a': {'mem': '16G'}})
    print(mems(None), allof(), mems('/a'), end=' | ')
    put('caps.json', {'each': {'mem': '1G'}, 'al': {'mem': '40G'}}); put('limits.json', [row])
    print(mems(None), allof() or 'none', G + '/caps.json' in C.Caps(G).caps()[1], judged().action == 'refuse', end=' | ')
    os.remove(G + '/caps.json'); put('limits.json', [{'cost': 'mem', 'who': 'each', 'per': 'now', 'max': '16G', 'then': 'kill'}, row])
    said = S.complaints(K, '', T.Limits(G))
    print(isinstance(T.Limits(G).snapshot(), T.Broken), mems(None), judged().line.startswith('over limit 2 '), len(said) == 1 and 'set cap --who each --mem 16G' in said[0], len(said))


{'retry': retry, 'burst': burst, 'sweep': sweep, 'leave': leave, 'caps': caps}[sys.argv[1]]()
