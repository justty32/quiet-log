# tree-eca-claude.sh: eca-codex (an eca on codex, so it does not carry claude) and eca-claude-mem (its source lists memory and holds a skill and hooks.json).
eca eca-codex codex
must eca-codex sh -c 'x=$(aos req "$1" eca ext ls) && ! echo "$x" | grep -qx claude' x "$P/eca-codex"
s=$W/src/eca-claude-mem
cp -r "$H/src/eca-claude" "$s"; mkdir -p "$s/eca/claude/skills/ec-skill"
echo '{"ext": ["memory"]}' >"$s/eca/claude/meta.json"
echo '{"PreToolUse": []}' >"$s/eca/claude/hooks.json"
printf -- '---\nname: ec-skill\ndescription: a skill for the fixture\n---\nSay nothing.\n' >"$s/eca/claude/skills/ec-skill/SKILL.md"
SRC=$s eca eca-claude-mem claude
must eca-claude-mem sh -c 'aos req "$1" eca claude ext ls | grep -qx memory' x "$P/eca-claude-mem"
