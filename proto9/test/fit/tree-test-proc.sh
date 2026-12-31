# tree-test-proc.sh: the holders the tests of proc and proc/hook change: tp-main (no log), tp-log (a log), and tp-hookd, the folder X/holder of tp-hook.
start tp-main "$W/src/holder"
start tp-log --log log "$W/src/holder"
start tp-hook "$W/src/holder"
for n in tp-main tp-log tp-hook; do up "$n" cwd; done
obj tp-hookd "$P/tp-hook/holder"
must tp-main test ! -e "$P/tp-main/log"
must tp-log aos req "$P/tp-log" holder say tp-control
must tp-hook aos req "$P/tp-hook" holder fire after_go
