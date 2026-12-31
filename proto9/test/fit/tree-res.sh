# tree-res.sh: res-held, a resource kernel with one place held by a take that stays in the background and one caller waiting for it.
start res-held --log res-held.log "$H/src/res"
up res-held res status
aos req "$P/res-held" res set screen --max 1 --says 'the screen' >/dev/null; aos req "$P/res-held" res set tokens --unit token >/dev/null
for i in 1 2; do
  aos req "$P/res-held" res take screen --from "rk-fixture-$i" --note 'a click' >"$W/rk-take-$i.out" 2>&1 &
  echo $! >>"$W/pids"
done
wait_for 10 sh -c 'aos req "$1" res queue | grep -q "waiting.*rk-fixture"' x "$P/res-held"
