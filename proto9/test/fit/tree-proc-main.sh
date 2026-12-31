# tree-proc-main.sh: procl, a bare proc with X/state and a log of 30 long lines, so X log has something to cut.
start procl --log log --env BARE_STATE=1 "$W/src/bare"
up procl state
for i in $(seq 30); do printf '2026-12-20T00:00:00Z bare: line %s %060d\n' "$i" 0 >>"$P/procl/log"; done
must procl test -f "$P/procl/state"
must agent aos req "$P/agent" src      # a word proc/decl may skip
