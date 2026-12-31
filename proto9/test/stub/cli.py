#!/usr/bin/env python3
"""cli.py: the only fake `claude` of the tests (eca.sh): a turn off screen (stream-json) or the screen with its hooks and inbox; never a model."""
# It runs as <work>/bin/claude and writes to <work>/work/<agent>.log: ARGV, READY, IN off|screen pid <text>, HANG pid child, HOG rc cap, MENU, ESC, STOP, TERM.
# Words in a prompt: HOLD the turn lasts until <work>/work/go-<agent> is there; NOTERM SIGTERM is ignored (off screen); HANG a child in a
# session of its own, then no answer; HOG a child that eats 192 MB at most. The answer: "stub (off|screen) <the say-words>".
# The screen: typed lines and what comes into the inbox join a running turn; /model a menu that leaves the inbox unread (key 1 leaves it);
# /exit ends; Escape stops the turn; "!cmd" runs cmd in the pane.
import json, os, re, select, signal, socket, subprocess, sys, time, tty, uuid

D = os.path.dirname(os.path.realpath(__file__))
W = os.path.join(os.path.dirname(D), 'work')
NAME = os.path.basename(os.environ.get('AOS_AGENT_SELF') or 'none')
ARGV, ME = sys.argv[1:], os.getpid()
EAT = 'import resource as r; r.setrlimit(r.RLIMIT_AS, (1 << 30,) * 2); a = [b"x" * (16 << 20) for _ in range(12)]'


def log(*words):
    with open(f'{W}/{NAME}.log', 'a') as fh:
        fh.write(' '.join(map(str, words)) + '\n')


def held(texts):
    return 'HOLD' in ' '.join(texts) and not os.path.exists(f'{W}/go-{NAME}')


def answer(how, texts):
    return f'stub ({how}) ' + ' '.join(sorted(set(re.findall(r'say-\w+', ' '.join(texts)))))


def emit(**event):
    print(json.dumps(event), flush=True)


def work(text):
    if 'NOTERM' in text:
        signal.signal(signal.SIGTERM, lambda *_: log('TERM', ME, 'ignored'))
    if 'HANG' in text:
        child = subprocess.Popen([sys.executable, f'{D}/stay', f'{W}/child-{NAME}'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
        log('HANG', ME, child.pid)
        while True:
            signal.pause()
    if 'HOG' in text:
        rc = subprocess.run([sys.executable, '-c', EAT], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode
        with open('/proc/self/cgroup') as fh:
            group = fh.read().split('::')[1].strip()
        with open(f'/sys/fs/cgroup{group}/memory.max') as fh:
            log('HOG', rc, fh.read().strip())
    while held([text]):
        time.sleep(0.05)


def stream():
    for line in sys.stdin:
        msg = json.loads(line)
        text = msg['message']['content']
        log('IN off', ME, json.dumps(text))
        emit(type='user', isReplay=True, uuid=msg['uuid'], message=msg['message'], parent_tool_use_id=None)
        work(text)
        emit(type='result', subtype='success', is_error=False, num_turns=1, result=answer('off', [text]),
             usage={'input_tokens': 5, 'output_tokens': 2}, user_message_uuids=[msg['uuid']])


class Screen:
    def __init__(self):
        self.path = f'{os.environ.get("TMPDIR") or "/tmp"}/{ME}.sock'
        self.hooks, self.srv = {}, None
        if '--settings' in ARGV:
            with open(ARGV[ARGV.index('--settings') + 1]) as fh:
                self.hooks = json.load(fh).get('hooks', {})
        if self.hooks:
            self.srv = socket.socket(socket.AF_UNIX)
            self.srv.bind(self.path)
            self.srv.listen(8)
        self.queue, self.turn, self.buf, self.menu = [], None, '', False      # turn: (prompt_id, texts)

    def hook(self, event, **more):
        env = dict(os.environ, CLAUDE_CODE_MESSAGING_SOCKET=self.path, CLAUDE_PID=str(ME))
        for group in self.hooks.get(event, []):
            for h in group.get('hooks', []):
                subprocess.run(h['command'], shell=True, input=json.dumps(dict(more, hook_event_name=event)).encode(), env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)

    def say(self, text):
        os.write(1, (text + '\r\n').encode())

    def take(self):
        text = self.queue.pop(0)
        self.turn = self.turn or (str(uuid.uuid4()), [])
        self.turn[1].append(text)
        log('IN screen', ME, json.dumps(text))
        self.hook('UserPromptSubmit', prompt=text, prompt_id=self.turn[0])

    def key(self, ch):
        """-> False when the person said /exit."""
        if self.menu:
            self.menu = ch != '1'
        elif ch == '\x1b' and self.turn:
            log('ESC', ME)
            self.hook('Interrupt', prompt_id=self.turn[0])
            self.turn = None
        elif ch in '\r\n':
            line, self.buf = self.buf, ''
            if line == '/model':
                self.menu = True
                log('MENU', ME)
            elif line == '/exit':
                return False
            elif line.startswith('!'):
                subprocess.run(line[1:], shell=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
            elif line:
                self.queue.append(line)
        elif ch >= ' ':
            self.buf += ch
        return True

    def run(self):
        tty.setraw(0)
        self.say('stub screen ready')
        sid = [b for a, b in zip(ARGV, ARGV[1:]) if a in ('--session-id', '--resume')]
        self.hook('SessionStart', source='startup', session_id=(sid or ['none'])[0])
        log('READY', ME)
        while True:
            while self.queue and not self.menu:
                self.take()
            for f in select.select([0] + ([self.srv] if self.srv and not self.menu else []), [], [], 0.05)[0]:
                if f == 0:
                    data = os.read(0, 4096).decode('utf-8', 'replace')
                    if not data or not all(self.key(c) for c in ([data] if data.startswith('\x1b') else data)):
                        return
                else:
                    with self.srv.accept()[0] as conn, conn.makefile('rb') as fh:
                        self.queue += [json.loads(line)['message']['content'] for line in fh]
            if self.turn and not self.menu and not self.queue and not held(self.turn[1]):
                (pid, texts), self.turn = self.turn, None
                self.hook('Stop', prompt_id=pid, stop_hook_active=False, last_assistant_message=answer('screen', texts))
                log('STOP', ME)
                self.say(answer('screen', texts))


log('ARGV', json.dumps(ARGV[:ARGV.index('--append-system-prompt')] if '--append-system-prompt' in ARGV else ARGV))
if '-p' in ARGV:
    stream()
else:
    Screen().run()
