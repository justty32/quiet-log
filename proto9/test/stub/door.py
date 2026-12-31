#!/usr/bin/env python3
"""door.py LOG DIR...: a fake .sock in each DIR and a TCP port (LOG.port), requests logged to LOG; "b HEX..." is answered with those bytes, piece by piece.
door.py pty DIR HEX...: runs "aos req DIR b HEX..." with a terminal as stdout and prints, in hex, what reached it."""
import os, socket, subprocess, sys, threading, time, tty


def serve(s, name):
    while True:
        c = s.accept()[0]
        line = c.makefile('rb').readline().decode().strip()
        if line:
            with open(sys.argv[1], 'a') as f:
                f.write(f'{name} {line}\n')
            w = line.split()
            parts = [bytes.fromhex(x) for x in w[1:]] if w[0] == 'b' else [f'{name} got {line}\n'.encode()]
            c.sendall(b'o %d\n' % sum(map(len, parts)))
            for p in parts:
                c.sendall(p)
                time.sleep(0.03)      # so that the pieces arrive as separate reads
            c.sendall(b'x 0\n')
        c.close()


def listen(family, addr, name):
    s = socket.socket(family)
    s.bind(addr)
    s.listen()
    threading.Thread(target=serve, args=(s, name)).start()
    return s


if sys.argv[1] == 'pty':
    m, s = os.openpty()
    tty.setraw(s)
    p = subprocess.Popen(['timeout', '8', 'aos', 'req', sys.argv[2], 'b', *sys.argv[3:]], stdin=subprocess.DEVNULL, stdout=s)
    os.close(s)
    got = b''
    try:
        while piece := os.read(m, 4096):
            got += piece
    except OSError:      # the other end is closed
        pass
    print(got.hex())
    sys.exit(p.wait())
for d in sys.argv[2:]:
    os.chdir(d)      # a short name: a path may be too long for a socket
    listen(socket.AF_UNIX, '.sock', os.path.basename(d))
port = listen(socket.AF_INET, ('127.0.0.1', 0), 'tcp').getsockname()[1]
with open(sys.argv[1] + '.port', 'w') as f:
    f.write(str(port))
