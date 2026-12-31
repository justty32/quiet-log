# tree-test-attention.sh: at2-attention, a node carrying attention, and at2-peer, whose mailbox stands in for delivery.
plain_src "$W/src/at2"
for n in at2-attention at2-peer; do start "$n" --log log "$W/src/at2"; done
up at2-peer agent mail ls
up at2-attention agent mail ls
must at2-attention aos req "$P/at2-attention" ext add attention
echo '{"butler":null}' >"$P/at2-attention/attention/conf.json"
up at2-attention attention status
export AT2_U=$P/at2-attention AT2_PEER=$P/at2-peer AT2_HOME=$H
