# tree-cost.sh: the installed cost type folders, and a money stat file.
obj cost-money "$H/spec/cost/money"
obj cost-time "$H/spec/cost/time"
obj cost-tokens "$H/spec/llm/costs/tokens"
obj cost-eca-scope "$H/spec/agent/eca/kernel/costs/scope"
obj cost-eca-load "$H/spec/agent/eca/kernel/costs/load"
export AOS_COST_TYPE=$H/spec/cost/money      # cost/type/value takes the type folder from the caller; only that spec reads it
echo '{"format": "cost.money/v1", "value": {"amount": 0.3, "currency": "USD"}}' >"$W/cost-money-stat.json"
obj cost-money-stat "$W/cost-money-stat.json"
