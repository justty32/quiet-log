#!/usr/bin/env python3
# fakeep.py: a fake endpoint for the tests of base, base/req, base/cmd and proc/kernel.
# Usage: fakeep.py unix PATH REPLY LOG | tcp PATH REPLY LOG ok|silent|bad|closed | fifo DIR REPLY LOG | fifos IN OUT REPLY LOG | gate PATH GATE | early PATH | stale PATH
#   unix: listens on the unix socket PATH. tcp: listens on 127.0.0.1, puts the pointer file PATH (token tok123) in place whole, then
#   answers the token line by the mode (ok: "ok" and goes on like unix; silent: nothing; bad: "no" and goes on; closed: closes). fifo: makes DIR/.in
#   and DIR/.out (FIFOs) and serves them; fifos: the same at the two names IN and OUT (made in this order). stale: binds PATH and exits at once, leaving a sock nobody answers.
#   gate: unix socket PATH; reads the request to its end, sends "o 2\nab" and "e 2\ncd" at once, waits until the file GATE exists (at most 8 s), then sends "x 3\n".
#   early: unix socket PATH; sends "o 2\nokx 0\n" and closes without reading the request.
# unix, tcp, fifo, fifos: per request reads the first line and stdin to the end of the input, writes them to LOG (the last request), appends a line to LOG.hits,
# and sends the bytes of the file REPLY as they are. A unix socket shows up at PATH only when it already listens. Runs until killed. Exit: 0, 2 for bad usage.
import os, socket, sys, time

TOKEN = b'tok123'
NARGS = {'unix': 4, 'tcp': 5, 'fifo': 4, 'fifos': 5, 'gate': 3, 'early': 2, 'stale': 2}


def record(buf, log):
    with open(log, 'wb') as f:
        f.write(buf)
    with open(log + '.hits', 'a') as f:
        f.write('x\n')


def read_all(c):
    buf = b''
    while True:
        d = c.recv(65536)
        if not d:
            return buf
        buf += d


def serve_fifos(pin, pout, reply, log):
    os.mkfifo(pin); os.mkfifo(pout)
    while True:
        with open(pin, 'rb') as f:
            record(f.read(), log)
        with open(pout, 'wb') as f:
            f.write(open(reply, 'rb').read())


def listen(path):
    s = socket.socket(socket.AF_UNIX); s.bind(path + '~'); s.listen(8); os.rename(path + '~', path)
    return s


def token_ok(c, how):
    line = b''
    while not line.endswith(b'\n'):
        b = c.recv(1)
        if not b:
            break
        line += b
    if line != TOKEN + b'\n' or how == 'closed':
        c.close(); return False
    if how == 'silent':
        return False      # left open, nothing said
    c.sendall(b'ok\n' if how == 'ok' else b'no\n')
    return True      # bad: serves all the same, so a caller that does not look at the word gets a whole reply


def gate(c, path):
    read_all(c)
    c.sendall(b'o 2\nab'); c.sendall(b'e 2\ncd')
    for _ in range(160):
        if os.path.exists(path):
            break
        time.sleep(0.05)
    c.sendall(b'x 3\n')


def main(a):
    if not a or len(a) != NARGS.get(a[0]):
        sys.exit(2)
    mode, path = a[0], a[1]
    if mode == 'stale':
        s = socket.socket(socket.AF_UNIX); s.bind(path); s.close(); return
    if mode == 'fifo':
        serve_fifos(os.path.join(path, '.in'), os.path.join(path, '.out'), a[2], a[3])
    if mode == 'fifos':
        serve_fifos(path, a[2], a[3], a[4])
    if mode == 'tcp':
        s = socket.socket(socket.AF_INET); s.bind(('127.0.0.1', 0)); s.listen(8)
        with open(path + '~', 'w') as f:
            f.write(f'tcp 127.0.0.1:{s.getsockname()[1]} {TOKEN.decode()}\n')
        os.rename(path + '~', path)
    else:
        s = listen(path)
    held = []      # silent connections stay open
    while True:
        c, _ = s.accept()
        if mode == 'tcp' and not token_ok(c, a[4]):
            held.append(c); continue
        try:
            if mode == 'early':
                c.sendall(b'o 2\nokx 0\n')
            elif mode == 'gate':
                gate(c, a[2])
            else:
                record(read_all(c), a[3])
                c.sendall(open(a[2], 'rb').read())
        except OSError:
            pass
        c.close()


main(sys.argv[1:])
