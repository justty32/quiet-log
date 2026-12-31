# tree-agentext-wca.sh: agent-wca, an agent with wca added; no webchat proc, no page.
agent agent-wca
must agent-wca aos req "$P/agent-wca" ext add wca
must agent-wca aos req "$P/agent-wca" wca session
