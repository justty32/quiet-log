# tree-core.sh: the first builder, alone: root, a kernel, a bare proc, an agent, a stopped agent, a plain folder, the aos executable, and what the other builders share.
mkdir -p "$W/cli/bin" "$W/plain" "$W/src/bare" "$W/src/holder"
cp "$FIT/bare.py" "$W/src/bare/.exec"; cp "$FIT/holder.py" "$W/src/holder/.exec"; chmod +x "$W"/src/*/.exec
# the CLIs of every eca here: programs that fail, first on the PATH of the real eca-llm, so no real CLI can be reached
for c in claude codex; do printf '#!/bin/sh\nexit 1\n' >"$W/cli/bin/$c"; done
printf '#!/bin/sh\nPATH="%s/cli/bin:$PATH" exec "%s/lib/agent/eca/eca-llm" "$@"\n' "$W" "$H" >"$W/cli/eca-llm"
chmod +x "$W/cli/eca-llm" "$W"/cli/bin/*

obj root "$R"
obj folder "$W/plain"
obj aos-cmd "$H/bin/aos"
start kernel --log kernel.log "$H/src/kernel"
start proc --log proc.log "$W/src/bare"
up kernel kernel ls
up proc state
agent agent
agent stopped      # its folder stays, with no sock and no state
aos req "$P/stopped" ctl stop >/dev/null
wait_for 10 is stopped stopped
