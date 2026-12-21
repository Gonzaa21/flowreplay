# FlowReplay

Regression testing for AI agents. Record tool calls, replay with the live model, and assert on the agent's decisions instead of exact text.

> Status: **v0.1 — MVP in development**. The API may change.

## The problem

Multi-step agents fail in ways that are hard to reproduce. Existing record-and-replay cassettes work well for deterministic runs, but break when:

- You change one sentence in the prompt and the whole transcript stops matching.
- The agent slightly adjusts a tool's arguments.
- A tool has side effects and cannot be re-run.

## The idea

Instead of recording the full conversation, FlowReplay records **at the tool boundary**. The model runs live and tools return what was recorded. Assertions target what the agent decided: which tool it called, with which fields, and in what order.

```
flow:    [model] -> tool(search) -> [model] -> tool(create_order) -> [model]
recorded:               ^^^^                      ^^^^
                        mocked, never executed
```

## Install

```bash
pip install flowreplay        # Python SDK (coming soon)
cargo install flowreplay-cli  # CLI (coming soon)
```

## Quick start

```python
from flowreplay import record_tool, replay_session

@record_tool
def search_products(query: str) -> list[dict]:
    ...

with replay_session("checkout-flow"):
    run_agent("I want two black t-shirts")
```

```bash
flowreplay list
flowreplay show checkout-flow
flowreplay replay checkout-flow
flowreplay diff checkout-flow checkout-flow-v2
```

## Project status

| Component | Status |
|---|---|
| Tool recording | In development |
| Replay with live model | In development |
| Configurable field matching | In development |
| Trajectory assertions | In development |
| Classified diff | In development |
| Web UI / cloud | Out of scope for v0.1 |

See [docs/SPEC.md](docs/SPEC.md) for the full scope and [docs/ROADMAP.md](docs/ROADMAP.md) for timelines.

## Documentation

- [MVP specification](docs/SPEC.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## License

MIT. See [LICENSE](LICENSE).
