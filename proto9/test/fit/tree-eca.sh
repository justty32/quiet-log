# tree-eca.sh: eca-kernel, and eca, an eca on claude that names that eca kernel.
start eca-kernel --log eca-kernel.log "$H/src/eca-kernel"
up eca-kernel eca-kernel status
eca eca claude --eca-kernel "$P/eca-kernel"
must eca sh -c 'aos req "$1" eca peek status | grep -qx "slot: none"' x "$P/eca"
