#!/bin/sh
# req-detail.sh: checks "main" and "main-detail" of base/req on X with fake endpoints (frames, codes, stdin, pointer files, incomplete replies, .in/.out, no falling back); leaves X as found.
# Usage: req-detail.sh (from the checker: AOS_OBJ, AOS_SPEC; AOS_SPEC is the base/req folder). Exit 0: all hold; 1: the first that fails (named on stderr).
# Starts probe: `aos req X help`. Works only in its own temp folder; X is not written. Takes about 3 s (a silent pointer is waited for 1 s). The order of the spellings: base/cmd cmd-req.sh.
REQ_TEST=$AOS_SPEC/test; . "$REQ_TEST/req-lib.sh"
D=$tmp/d; mkdir "$D"

# the first line: blank, empty or quote-led arguments are JSON strings, the rest as they are; stdin follows as it is, nothing else; an empty argv is an empty line
reply "$tmp/r" 'o 3\nabce 2\nxyx 7\n'; ep unix "$D/.sock" "$tmp/r" "$tmp/l"
out=$(aos req "$D" 'a b' '' '"q' 'x"y' "$(printf 't\tb')" plain 2>"$tmp/err"); rc=$?
[ "$(head -n 1 "$tmp/l")" = "$(printf '%s' '"a b" "" "\"q" x"y "t\tb" plain')" ] || fail "the first line is '$(head -n 1 "$tmp/l")'"
# frames: o and e apart, the end frame's code (255 is the top)
[ "$out" = abc ] && [ "$rc" -eq 7 ] || fail "frames: stdout '$out' rc $rc, expected abc and 7"
[ "$(cat "$tmp/err")" = xy ] || fail "frames: stderr '$(cat "$tmp/err")', expected xy"
reply "$tmp/r" 'x 255\n'; printf 'line1\nline2' | aos req "$D" >/dev/null 2>&1; rc=$?
[ "$rc" -eq 255 ] || fail "end frame x 255 gave $rc"
[ "$(cat "$tmp/l")" = "$(printf '\nline1\nline2')" ] || fail "an empty argv did not give an empty first line followed by stdin"
# an incomplete reply: a bad header, something after the end frame: 125 and one more English line (no end frame at all: base/cmd cmd-req.sh)
for bad in 'zz 1\n' 'o 1\nax 0\no 1\nb'; do
  reply "$tmp/r" "$bad"; out=$(aos req "$D" x 2>&1); rc=$?
  [ "$rc" -eq 125 ] || fail "incomplete reply '$bad': exit $rc, expected 125"
  printf '%s\n' "$out" | tail -n 1 | grep -q '[A-Za-z]' || fail "incomplete reply '$bad': no English line"
done

# .in/.out alone is used; a run of an object with no exec metatable fails and does not turn into a request
mkdir "$tmp/e"; reply "$tmp/rf" 'o 4\nFIFOx 0\n'; ep fifo "$tmp/e" "$tmp/rf" "$tmp/lf"
[ "$(aos req "$tmp/e" x 2>/dev/null)" = FIFO ] || fail ".in/.out alone was not used"
n=$(hits "$tmp/lf"); aos exec "$tmp/e" x >/dev/null 2>&1 && fail "exec of an object with no exec metatable succeeded"
[ "$(hits "$tmp/lf")" = "$n" ] || fail "a run that could not start turned into a request"

# a pointer file: the token, then ok, then the same bytes; no ok, a wrong word or a close: 125 (not hang, not success); no such line: not a sock
reply "$tmp/ok" 'o 2\nokx 0\n'
mkdir "$tmp/p"; ep tcp "$tmp/p/.sock" "$tmp/ok" "$tmp/lp" ok
[ "$(aos req "$tmp/p" x 2>/dev/null)" = ok ] || fail "a pointer file whose port says ok was not served"
[ "$(cat "$tmp/lp")" = x ] || fail "the pointer's request was '$(cat "$tmp/lp")' (the ok line must not be in it)"
for how in silent bad closed; do
  mkdir "$tmp/p$how"; ep tcp "$tmp/p$how/.sock" "$tmp/ok" "$tmp/lp$how" "$how"
  timeout 4 aos req "$tmp/p$how" x >/dev/null 2>&1; rc=$?
  [ "$rc" -eq 125 ] || fail "pointer, port answers '$how': exit $rc, expected 125 within 1 s of the token"
done
mkdir "$tmp/junk"; echo 'hello' > "$tmp/junk/.sock"
aos req "$tmp/junk" x >/dev/null 2>&1; rc=$?
[ "$rc" -eq 127 ] || fail "a regular file that holds no pointer line was taken for a sock (exit $rc, expected 127)"

# only the spelling taken is used: a mapping to a non-sock falls to N/.sock; a dead N/.sock does not fall back to N.sock
mkdir "$tmp/o"; echo '{"mapping": {".sock": "m.sock"}}' > "$tmp/o/meta.json"; echo plain > "$tmp/o/m.sock"
ep unix "$tmp/o/.sock" "$tmp/ok" "$tmp/lo"
[ "$(aos req "$tmp/o" x 2>/dev/null)" = ok ] || fail "a mapping to a non-sock did not fall to N/.sock"
mkdir "$tmp/q"; python3 "$REQ_TEST/fakeep.py" stale "$tmp/q/.sock"
ep unix "$tmp/q.sock" "$tmp/ok" "$tmp/lq"
aos req "$tmp/q" x >/dev/null 2>&1 && fail "a dead N/.sock fell back to N.sock"
[ "$(hits "$tmp/lq")" = 0 ] || fail "a dead N/.sock was followed by a request to N.sock"
exit 0
