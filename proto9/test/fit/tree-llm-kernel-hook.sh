# tree-llm-kernel-hook.sh: llm-kernel-hook, an llm kernel with two before_call hooks, and llm-kernel-hook-dom, its folder X/llm.
start llm-kernel-hook "$H/src/llm"
up llm-kernel-hook llm status
must llm-kernel-hook aos req "$P/llm-kernel-hook" llm hook before_call add -- /bin/true
must llm-kernel-hook aos req "$P/llm-kernel-hook" llm hook before_call add -b --content --name lh-gate -- /bin/true
obj llm-kernel-hook-dom "$P/llm-kernel-hook/llm"
