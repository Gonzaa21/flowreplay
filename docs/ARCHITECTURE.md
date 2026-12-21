# Architecture

## Overview

```
+-------------------+        +----------------------+
|  Agent (Python)   |        |  CLI (Rust)          |
|  @record_tool     | <----> |  record/replay/diff  |
+---------+---------+        +----------+-----------+
          |                             |
          v                             v
+-------------------+        +----------------------+
|  Recorder SDK     | -----> |  SQLite (traces)     |
+-------------------+        +----------------------+
```

## Components

### Python SDK

- `@record_tool`: wraps a function, captures arguments, result, error, and duration, and writes them to the active session.
- `replay_session`: opens a record or replay session. In replay, the decorator returns recorded output instead of executing.
- Example adapter: a minimal agent with two or three tools, one of them stateful.

### Rust core

- Storage: SQLite with versioned migrations.
- Matching: compares arguments according to config (`strict` or `fuzzy`).
- Diff: classifies divergences between two runs.
- CLI: `record`, `replay`, `diff`, `list`, `show`.

## Data model

```sql
CREATE TABLE runs (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  meta TEXT
);

CREATE TABLE steps (
  id INTEGER PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(id),
  seq INTEGER NOT NULL,
  tool TEXT NOT NULL,
  args TEXT NOT NULL,
  result TEXT,
  error TEXT,
  duration_ms INTEGER
);
```

## Design decisions

| Decision | Reason |
|---|---|
| Record at the tool boundary | Survives prompt changes and avoids TLS interception. |
| Live model during replay | Assertions focus on decisions, not generated text. |
| SQLite | Serverless, portable, easy to inspect. |
| Rust for the core | Performance, single cross-platform binary, good CLI experience. |
| Versioned JSON format | Allows a later move to OpenTelemetry without breaking data. |

## Compatibility

- Windows 11 and Linux are v0.1 targets.
- macOS planned, not guaranteed until tested.
