# tree-cmd.sh: inst-cmd (the checker's aos-inst: a program that is not aos), a small spec folder, the same one broken, and spec/spec itself.
obj inst-cmd "$HERE/checker/aos-inst"
must inst-cmd test -x "$HERE/checker/aos-inst"
S=$W/cmd-specs; mkdir -p "$S/sample" "$S/broken"
echo 'The folder above the sample spec folders.' >"$S/readme.md"      # what their ← line names
for d in sample broken; do
  printf '%s\n' 'This file is the entry of a small sample spec folder built by the fit fixture.' '' '# sample' '' \
    '← [up](../readme.md)' '' 'A sample.' '' '## Contents' '' '| File | What it is |' '|---|---|' >"$S/$d/readme.md"
  printf '%s\n' 'This file is the one page of the sample spec folder.' '' '# sample: main' '' '← [sample](readme.md)' '' '## A rule' '' '- X exits 0.' >"$S/$d/main.md"
done
echo '| [main.md](main.md) | The one page |' >>"$S/sample/readme.md"      # broken: its Contents leave main.md out
echo >>"$S/broken/readme.md"
obj spec-folder "$S/sample"
obj spec-broken "$S/broken"
obj spec-self "$SPEC/spec"
