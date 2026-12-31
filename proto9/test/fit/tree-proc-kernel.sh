# tree-proc-kernel.sh: agent-kernel, an agent with the kernel domain added.
agent agent-kernel
must agent-kernel aos req "$P/agent-kernel" ext add kernel
up agent-kernel kernel ls
