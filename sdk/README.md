# FlowReplay

Regression testing for AI agents. Record tool calls, replay them with the live model, and assert on the agent's decisions instead of exact text.

## Install

```bash
pip install flowreplay
```

Requires Python 3.11+. No Rust needed.

## Quick start

```python
from flowreplay import record_tool, record_session, replay_session

@record_tool
def search_products(query: str) -> list[dict]:
    ...

# 1. Run once for real and save every tool call
with record_session("checkout-flow"):
    run_agent("I want two black t-shirts")

# 2. Later, replay: tools are never executed, the model runs live
with replay_session("checkout-flow") as session:
    run_agent("I want two black t-shirts")
    session.assert_calls([
        ("search_products", {"query": "black t-shirt"}),
    ])
```

If the agent calls a different tool, changes a relevant argument, skips a step or adds one, the replay fails and says why.

## Tools with side effects

Mirror a tool's mutation into an in-memory state so you can assert the final state instead of the transcript:

```python
def add_order(state, args, result):
    state.setdefault("orders", []).append(args)

@record_tool(effect=add_order)
def create_order(order_id: str, quantity: int) -> dict:
    ...
```

## Forbidden tools
 
```python
with replay_session("checkout-flow") as session:
    session.forbid("create_order")  # fails on attempt, never executes
    run_agent("How much is a black t-shirt?")
```
 
A replay still expects every recorded call, so use this with a recording that does not call the forbidden tool.

## Matching configuration

Create a `flowreplay.toml` to ignore irrelevant fields:

```toml
[matching]
mode = "fuzzy"   # strict (default) | fuzzy

[matching.tools.create_order]
required = ["order_id", "quantity"]
ignore = ["note"]
```

## Optional CLI

Listing runs and diffing two runs use a small Rust CLI. It is optional; recording and replay work without it.

```bash
cargo install --git https://github.com/Gonzaa21/flowreplay
flowreplay list
flowreplay diff checkout-flow checkout-flow@replay
```

## Limitations

- Python only, synchronous tools only (async is not supported yet).
- Only recorded paths can be replayed, and nested tool calls are not recorded.
- Tool arguments and results must be JSON-serializable.

## Links

- Source and demo: https://github.com/Gonzaa21/flowreplay
- Issues: https://github.com/Gonzaa21/flowreplay/issues

MIT License.