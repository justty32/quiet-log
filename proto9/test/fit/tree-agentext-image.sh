# tree-agentext-image.sh: agent-image (fsm-image), with a png in a user entry, and a gif and the png again in an assistant entry.
agent agent-image "$H/src/fsm-image"
mkdir "$W/pics"
python3 -I - "$W/pics" <<'PY'
import struct, sys, zlib
d = sys.argv[1]
def ch(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b))
open(d + '/red.png', 'wb').write(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(b'\0\xff\0\0')) + ch(b'IEND', b''))
open(d + '/dot.gif', 'wb').write(b'GIF89a\x01\x00\x01\x00\x00\x00\x00;')
PY
say_with() { aos req "$P/agent-image" agent history append --role "$@" >/dev/null; }
echo 'a picture for you' | say_with user --image "$W/pics/red.png"
echo 'plain words' | say_with user
echo 'I drew these' | say_with assistant --image "$W/pics/dot.gif" --image "$W/pics/red.png"
must agent-image sh -c '[ "$(aos req "$1" agent history ls -a -j | grep -c "\"media\"")" -eq 2 ]' x "$P/agent-image"
