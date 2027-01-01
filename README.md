# FlowReplay

[![PyPI](https://img.shields.io/pypi/v/flowreplay)](https://pypi.org/project/flowreplay/)
[![Python](https://img.shields.io/pypi/pyversions/flowreplay)](https://pypi.org/project/flowreplay/)
[![License](https://img.shields.io/github/license/Gonzaa21/flowreplay)](LICENSE)
[![CI](https://github.com/Gonzaa21/flowreplay/actions/workflows/ci.yml/badge.svg)](https://github.com/Gonzaa21/flowreplay/actions/workflows/ci.yml)

Regression testing for AI agents. Record tool calls, replay with the live model, and assert on the agent's decisions instead of exact text.

> Status: **v0.1.1 — first release**. Feedback welcome.

![FlowReplay demo](docs/demotest.gif)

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

## Where FlowReplay fits
 
| Layer | Question it answers | Covered by FlowReplay |
|---|---|---|
| Unit tests | Does each tool work? | No: tools are not executed during replay |
| Agent regression | Did the agent make the same tool decisions? | Yes |
| Evaluations | Is the answer any good? | No |
 
Known limitations:
 
- Synchronous tools only (no async).
- Only recorded paths can be replayed: a new call fails with `UnrecordedCall`.
- A tool called from inside another tool is not recorded.
- Nested paths in the matching rules do not reach into lists.
- Recorded errors are raised as `ToolError`.

## Install

```bash
pip install flowreplay
```

Requires Python 3.11+. Record and replay run entirely in the Python SDK.

### Try the demo

```bash
git clone https://github.com/Gonzaa21/flowreplay
cd flowreplay
pip install -e "./sdk[dev]"
python examples/demo.py   # record, replay, break the agent, diff
```

The demo's diff step uses the optional Rust CLI (`cargo install --path .`).

### From source

```bash
pip install -e "./sdk[dev]"
cargo install --path .
```

### From a release

Download the binary for your system from [Releases](https://github.com/Gonzaa21/flowreplay/releases), rename it to `flowreplay` (`flowreplay.exe` on Windows) and add it to your `PATH`. On Linux, run `chmod +x flowreplay`. Then install the SDK:

```bash
pip install flowreplay
```

## Quick start

```python
from flowreplay import record_session, record_tool, replay_session

@record_tool
def search_products(query: str) -> list[dict]:
    ...

with record_session("checkout-flow"):   # tools run for real
    run_agent("I want two black t-shirts")

with replay_session("checkout-flow") as session:   # tools return the recording
    run_agent("I want two black t-shirts")
    session.assert_calls([("search_products", {"query": "black t-shirt"})])
```

A replay fails if the agent does not make the recorded calls in the recorded order.

For tools that change state, `@record_tool(effect=fn)` runs `fn(state, args, result)` during record and replay, so you can assert on `session.state`.

```bash
flowreplay record checkout-flow -- python my_agent.py
flowreplay replay checkout-flow -- python my_agent.py
flowreplay list
flowreplay show checkout-flow
flowreplay diff checkout-flow checkout-flow@replay
```

`record` and `replay` override the session mode and name, so use them with a script that opens one session. Matching rules live in [flowreplay.toml](flowreplay.toml): `strict` compares every field not in `ignore`; `fuzzy` compares only `required` fields (if declared) and ignores case and extra spaces.

Safety: after a replay starts, calling a tool outside a session raises instead of executing, until a recording starts. Calls made *before* the first replay are not covered: set `FLOWREPLAY_MODE=replay` in CI for that.

Arguments and results are stored as JSON. For other types use `@record_tool(encoder=..., decoder=...)`; without a `decoder`, replay returns the plain JSON value.

A replay uses the latest successful recording and prints its run id. To pin one: `replay_session(name, run=ID)` or `flowreplay replay NAME --run ID -- ...`.

`assert_calls` compares only the fields you list, so extra arguments are not detected.

`session.forbid("create_order")` makes any later attempt to call that tool raise `ForbiddenCall` without executing it. The session fails even if the agent catches the error.

Limitations: synchronous tools only (no async); a tool called from inside another tool is not recorded; recorded errors are raised as `ToolError`.

## Using a real model

`examples/llm_agent.py` runs the shop agent with a real model. It is free with [Ollama](https://ollama.com/download), which runs on your machine.

```bash
ollama pull qwen3:8b
pip install openai
python examples/llm_agent.py record
python examples/llm_agent.py replay              # passes
python examples/llm_agent.py replay --reworded   # new wording, same decisions: should pass
python examples/llm_agent.py replay --changed    # orders 3: fails
flowreplay diff checkout-llm checkout-llm@replay
```

The `openai` package is only the client: with the default settings, requests go to your local Ollama.

| Variable | Default | Purpose |
|---|---|---|
| `LLM_BASE_URL` | `http://localhost:11434/v1` | Any OpenAI-compatible server |
| `LLM_MODEL` | `qwen3:8b` | Model name |
| `LLM_API_KEY` | `ollama` | API key for hosted providers |
| `LLM_REASONING` | unset | Set to `none` to turn off thinking in Ollama |

In PowerShell, set a variable with `$env:LLM_REASONING="none"`.

Replay still calls the model; only the tools are replaced by the recording. Models can vary between runs, even with temperature 0.

## Project status

| Component | Status |
|---|---|
| Tool recording | Implemented |
| Replay with live model | Implemented |
| Configurable field matching | Implemented |
| Trajectory assertions | Implemented |
| Classified diff | Implemented |
| Web UI / cloud | Out of scope for v0.1 |

See [docs/SPEC.md](docs/SPEC.md) for the full scope and [docs/ROADMAP.md](docs/ROADMAP.md) for timelines.

## Documentation

- [MVP specification](docs/SPEC.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## License

MIT. See [LICENSE](LICENSE).
