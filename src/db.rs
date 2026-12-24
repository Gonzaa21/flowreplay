//! Read access to the traces written by the Python SDK.

use std::path::Path;

use anyhow::{Context, Result, bail};
use rusqlite::{Connection, OpenFlags};
use serde_json::Value;

const SCHEMA_VERSION: i64 = 1;

pub struct Run {
    pub id: String,
    pub name: String,
    pub started_at: String,
    pub status: String,
    pub steps: i64,
}

pub struct Step {
    pub seq: i64,
    pub tool: String,
    pub args: Value,
    pub result: Option<Value>,
    pub error: Option<String>,
    pub duration_ms: Option<i64>,
}

pub fn open(path: &Path) -> Result<Connection> {
    let conn = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY)
        .with_context(|| format!("no traces found at {}", path.display()))?;
    let version: i64 = conn.query_row("PRAGMA user_version", [], |r| r.get(0))?;
    if version != SCHEMA_VERSION {
        bail!("unsupported schema version {version} (expected {SCHEMA_VERSION})");
    }
    Ok(conn)
}

const SELECT_RUNS: &str = "SELECT id, name, started_at, status, \
    (SELECT COUNT(*) FROM steps WHERE run_id = runs.id) FROM runs";

fn to_run(row: &rusqlite::Row) -> rusqlite::Result<Run> {
    Ok(Run {
        id: row.get(0)?,
        name: row.get(1)?,
        started_at: row.get(2)?,
        status: row.get(3)?,
        steps: row.get(4)?,
    })
}

pub fn list(conn: &Connection) -> Result<Vec<Run>> {
    let mut query = conn.prepare(&format!("{SELECT_RUNS} ORDER BY started_at"))?;
    let runs = query.query_map([], to_run)?.collect::<Result<_, _>>()?;
    Ok(runs)
}

/// Finds a run by id, or the latest run with that name.
pub fn find(conn: &Connection, key: &str) -> Result<Run> {
    let sql = format!(
        "{SELECT_RUNS} WHERE id = ?1 OR name = ?1 ORDER BY started_at DESC, rowid DESC LIMIT 1"
    );
    conn.query_row(&sql, [key], to_run)
        .with_context(|| format!("run not found: {key}"))
}

pub fn steps(conn: &Connection, run_id: &str) -> Result<Vec<Step>> {
    let mut query = conn.prepare(
        "SELECT seq, tool, args, result, error, duration_ms FROM steps \
         WHERE run_id = ?1 ORDER BY seq",
    )?;
    let mut rows = query.query([run_id])?;
    let mut steps = Vec::new();
    while let Some(row) = rows.next()? {
        let result: Option<String> = row.get(3)?;
        steps.push(Step {
            seq: row.get(0)?,
            tool: row.get(1)?,
            args: serde_json::from_str(&row.get::<_, String>(2)?)?,
            result: result.map(|r| serde_json::from_str(&r)).transpose()?,
            error: row.get(4)?,
            duration_ms: row.get(5)?,
        });
    }
    Ok(steps)
}
