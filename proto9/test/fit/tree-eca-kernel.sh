# tree-eca-kernel.sh: eca-kernel-held, an eca kernel with one slot held by a take that stays in the background.
start eca-kernel-held --log eca-kernel-held.log "$H/src/eca-kernel"
up eca-kernel-held eca-kernel status
aos req "$P/eca-kernel-held" eca-kernel take claude --from ek-fixture >"$W/ek-take.out" 2>&1 &
echo $! >>"$W/pids"
wait_for 10 sh -c 'aos req "$1" eca-kernel queue | grep -q "held.*claude.*ek-fixture"' x "$P/eca-kernel-held"
