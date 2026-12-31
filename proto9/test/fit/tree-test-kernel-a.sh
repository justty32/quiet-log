# tree-test-kernel-a.sh: ka-kern, a kernel under the root whose children the tests of proc/kernel start and stop.
start ka-kern "$H/src/kernel"
up ka-kern kernel ls
