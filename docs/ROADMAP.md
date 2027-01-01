# Roadmap

## v0.1 — MVP (released)
- Tool recording in SQLite.
- Strict and flexible replay.
- Configurable field matching.
- Trajectory and final-state assertions.
- Classified diff.
- Packaging and a reproducible one-command demo.

## v0.1.2 — Fixes from early feedback
- Distinct `UnrecordedCall` error (subclass of `ReplayMismatch`) instead of an empty response.
- `forbid()` for tools (fails on attempt).
- Full-path matching for nested fields (#1).
- README: "Where FlowReplay fits" and known limitations.

## v0.2 — Matching and state
- Volatile fields with stable aliases (#1).
- Array matching: by index, by key, unordered (#1).
- Replay-side environment state for read-after-write.
- `on_miss` modes (fail / live / fake) and saving unrecorded calls.
- Fixed clock and deterministic ID helpers.
- Async tool support and nested tool calls.

## v0.3 — Integrations
- OpenTelemetry GenAI trace export and import.
- Adapters for common frameworks (LangGraph, OpenAI SDK, MCP).
- HTML diff report.

## v0.4 — Team use
- Comparison across multiple runs, not just pairs.
- Official GitHub Actions integration.
- Tool contract change detection on re-record.

## Exploration
- Optional HTTP proxy for tools that bypass the SDK.
- "Live sampling" mode to run a subset of tests against real APIs.