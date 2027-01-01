# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versioning follows [SemVer](https://semver.org/).

## [0.1.0] 24/12/2026

First version of the MVP, to be released as 0.1.0.

### Added

- @record_tool decorator that stores tool name, arguments, result, error and duration in SQLite.
- record_session and replay_session. During replay, tools return the recording and are not executed.
- Strict and fuzzy matching, with required and ignore fields per tool in flowreplay.toml.
- Trajectory assertions with assert_calls, and final-state assertions through effect and session.state.
- encoder and decoder options for values that are not plain JSON.
- CLI with record, replay, list, show and diff. replay --run pins a recording.
- Classified diff: different argument, tool or result, and missing or extra step.
- Scripted example agent, one-command demo and an example with a real model (Ollama or any OpenAI-compatible server).
- CI on Linux and Windows.

## [0.1.1]

### Added

- `assert_calls(..., exact=True)` requires every argument to match.
- improve demo gif in the README

## [0.1.2]
 
### Added
 
- `UnrecordedCall`, a subclass of `ReplayMismatch`, for calls with no matching recording.
- `session.forbid()`: fails on attempt, without executing the tool (`ForbiddenCall`).
- Dotted paths for nested fields in `required` and `ignore` (part of #1).
- README: "Where FlowReplay fits" and known limitations.