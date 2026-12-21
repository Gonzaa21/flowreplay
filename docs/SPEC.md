# MVP Specification — FlowReplay v0.1

## Positioning

Regression testing for AI agents. Record tool calls, replay with the live model, and assert on the agent's decisions instead of exact text.

## Target user

A developer building a Python agent who wants to run tests in CI without burning API credits or breaking on minor prompt tweaks.

## Problem

Current cassettes fail for three reasons:

1. Exact matching: any prompt change invalidates the record.
2. Rigid arguments: small parameter tweaks break replay.
3. State: tools with side effects cannot be re-run.

## Scope

### Included in v0.1

1. **Recording.** The `@record_tool` decorator stores tool name, arguments, result, error, and duration in SQLite, grouped by run.
2. **Replay.** In replay mode, tools return recorded output and the model runs live. Strict mode requires exact matches.
3. **Configurable matching.** A config file declares which fields to compare and which to ignore.
4. **Trajectory assertions.** Verify which tools were called, in what order, and with which key fields.
5. **Stateful tools.** An in-memory replica records mutations so you can assert the final state instead of the transcript.
6. **Diff.** `flowreplay diff A B` compares two runs and classifies each divergence: different argument, different tool, missing step, extra step, different result.
7. **CLI.** `record`, `replay`, `diff`, `list`, `show`.

### Out of scope for v0.1

- Web interface.
- User accounts and cloud storage.
- HTTP proxy with TLS interception.
- Deterministic model reproduction.
- Languages other than Python.
- OpenTelemetry export (planned for v0.2).
- LLM-as-judge evaluation.

## Architecture

- Python SDK: decorator and adapter for the example agent.
- Rust core: SQLite storage, matching, diff, exposed as a CLI.
- Versioned trace format (JSON inside SQLite), with fields that map to OpenTelemetry.
- Example agent with 2–3 tools, one of them stateful.

## Matching configuration

`flowreplay.toml`:

```toml
[matching]
mode = "strict" # strict | fuzzy

[matching.tools.create_order]
required = ["order_id", "amount"]
ignore = ["note", "timestamp"]

[matching.tools.search_products]
required = ["query"]
ignore = ["limit", "locale"]
```

## Stages and measurable goals

| Stage | Goal |
|---|---|
| 1. Schema and recording | Record 10 runs of the example agent and list them from the CLI. |
| 2. Strict replay | Reproduce a run without calling real tools. |
| 3. Flexible matching | Change the prompt and keep the test green. |
| 4. State and assertions | Validate final state and call order. |
| 5. Classified diff | Show divergences with their type. |
| 6. Packaging | README, one-command demo, Windows and Linux binaries, CI. |

## Success criteria

- After changing the prompt without altering decisions, the test passes with existing cassettes.
- If the agent picks another tool or changes a relevant field, the test fails and the diff explains why.
- An outsider can install and run the demo in under 10 minutes.
- Works on Windows 11 and Linux.

## Risks

- Agent frameworks change fast: the SDK must stay minimal and framework-agnostic.
- Flexible matching can hide real regressions: strict mode is the default.
- If the diff adds little over a manual comparison, the project loses its reason to exist.

## Post-MVP go/no-go

At least 3–5 outside developers try it and one uses it in a real project, or issues and feature requests appear. Without that signal, the project stays as a portfolio piece.
