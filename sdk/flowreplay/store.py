"""SQLite storage for runs and steps."""

import json
import os
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

# One entry per schema version. Append new ones; never edit old ones.
MIGRATIONS = [
    """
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
    """,
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class Store:
    def __init__(self, path: str | None = None):
        file = Path(path or os.environ.get("FLOWREPLAY_DB", ".flowreplay/traces.db"))
        file.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(file, check_same_thread=False)
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            self.db.executescript(f"BEGIN; {script} PRAGMA user_version = {number}; COMMIT;")

    def create_run(self, name: str, mode: str) -> str:
        run_id = uuid.uuid4().hex[:12]
        with self.db:
            self.db.execute(
                "INSERT INTO runs (id, name, started_at, status, meta) VALUES (?, ?, ?, 'running', ?)",
                (run_id, name, _now(), json.dumps({"format": 1, "mode": mode})),
            )
        return run_id

    def finish_run(self, run_id: str, status: str) -> None:
        with self.db:
            self.db.execute(
                "UPDATE runs SET finished_at = ?, status = ? WHERE id = ?",
                (_now(), status, run_id),
            )

    def add_step(self, run_id, seq, tool, args, result, error, duration_ms) -> None:
        """`args` and `result` are already JSON text."""
        with self.db:
            self.db.execute(
                "INSERT INTO steps (run_id, seq, tool, args, result, error, duration_ms) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (run_id, seq, tool, args, result, error, duration_ms),
            )

    def recording(self, name: str, run: str | None = None) -> tuple[str, str, list[dict]]:
        """Id, start time and steps of a successful recording called `name`.

        Without `run`, the latest one. Warns if a newer attempt did not succeed.
        """
        rows = self.db.execute(
            "SELECT id, started_at, status FROM runs WHERE name = ? "
            "AND json_extract(meta, '$.mode') = 'record' "
            "ORDER BY started_at DESC, rowid DESC",
            (name,),
        ).fetchall()
        row = next((r for r in rows if r[2] == "ok" and run in (None, r[0])), None)
        if row is None:
            wanted = f"run {run!r} of {name!r}" if run else f"recording named {name!r}"
            raise LookupError(f"no successful {wanted}; record it first")
        if run is None and row != rows[0]:
            print(
                f"flowreplay: warning: newer recording {rows[0][0]} is {rows[0][2]!r}; "
                f"using older run {row[0]}",
                file=sys.stderr,
            )
        rows = self.db.execute(
            "SELECT tool, args, result, error FROM steps WHERE run_id = ? ORDER BY seq",
            (row[0],),
        )
        return row[0], row[1], [
            {
                "tool": tool,
                "args": json.loads(args),
                "result": None if result is None else json.loads(result),
                "error": error,
            }
            for tool, args, result, error in rows
        ]

    def close(self) -> None:
        self.db.close()
