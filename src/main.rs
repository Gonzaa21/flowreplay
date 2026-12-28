mod db;
mod diff;
mod matching;

use std::path::PathBuf;
use std::process::{Command, ExitCode};

use anyhow::{Context, Result};
use clap::{Parser, Subcommand};

#[derive(Parser)]
#[command(version, about = "Regression testing for AI agents")]
struct Cli {
    /// Trace database
    #[arg(long, env = "FLOWREPLAY_DB", default_value = ".flowreplay/traces.db")]
    db: PathBuf,
    /// Matching configuration
    #[arg(long, env = "FLOWREPLAY_CONFIG", default_value = "flowreplay.toml")]
    config: PathBuf,
    #[command(subcommand)]
    command: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    /// Run a command, recording its tool calls
    Record {
        name: String,
        #[arg(last = true, required = true)]
        command: Vec<String>,
    },
    /// Run a command against a recording
    Replay {
        name: String,
        /// Recorded run id to replay (default: latest successful)
        #[arg(long)]
        run: Option<String>,
        #[arg(last = true, required = true)]
        command: Vec<String>,
    },
    /// List recorded runs
    List,
    /// Show the steps of a run
    Show { run: String },
    /// Compare two runs (exit code 1 if they differ)
    Diff { a: String, b: String },
}

fn main() -> ExitCode {
    match run(Cli::parse()) {
        Ok(code) => ExitCode::from(code),
        Err(error) => {
            eprintln!("error: {error:#}");
            ExitCode::from(2)
        }
    }
}

fn run(cli: Cli) -> Result<u8> {
    match cli.command {
        Cmd::Record {
            ref name,
            ref command,
        } => return spawn(&cli, "record", name, None, command),
        Cmd::Replay {
            ref name,
            ref run,
            ref command,
        } => return spawn(&cli, "replay", name, run.as_deref(), command),
        Cmd::List => {
            for r in db::list(&db::open(&cli.db)?)? {
                println!(
                    "{}  {}  {:<7} {:>3} steps  {}",
                    r.id, r.started_at, r.status, r.steps, r.name
                );
            }
        }
        Cmd::Show { run } => {
            let conn = db::open(&cli.db)?;
            let run = db::find(&conn, &run)?;
            println!("{} ({}, {})", run.name, run.id, run.status);
            for s in db::steps(&conn, &run.id)? {
                let outcome = match (&s.error, &s.result) {
                    (Some(e), _) => format!("error: {e}"),
                    (None, Some(r)) => r.to_string(),
                    (None, None) => String::new(),
                };
                println!(
                    "#{} {} {} -> {outcome} ({} ms)",
                    s.seq,
                    s.tool,
                    s.args,
                    s.duration_ms.unwrap_or(0)
                );
            }
        }
        Cmd::Diff { a, b } => {
            let conn = db::open(&cli.db)?;
            let config = matching::Config::load(&cli.config)?;
            let steps = |key: &str| -> Result<_> {
                let run = db::find(&conn, key)?;
                // A failed replay is expected; a failed or unfinished recording is not.
                let failed_recording = run.status == "failed" && !run.name.ends_with("@replay");
                if run.status == "running" || failed_recording {
                    eprintln!("warning: run {} ({}) is '{}'", run.id, run.name, run.status);
                }
                db::steps(&conn, &run.id)
            };
            let lines = diff::diff(&steps(&a)?, &steps(&b)?, &config);
            if lines.is_empty() {
                println!("no differences");
            } else {
                println!("{}", lines.join("\n"));
                return Ok(1);
            }
        }
    }
    Ok(0)
}

/// Record and replay happen inside the agent's process; the CLI only sets it up.
fn spawn(
    cli: &Cli,
    mode: &str,
    name: &str,
    baseline: Option<&str>,
    command: &[String],
) -> Result<u8> {
    let mut child = Command::new(&command[0]);
    if let Some(id) = baseline {
        child.env("FLOWREPLAY_BASELINE", id);
    }
    let status = child
        .args(&command[1..])
        .env("FLOWREPLAY_MODE", mode)
        .env("FLOWREPLAY_RUN", name)
        .env("FLOWREPLAY_DB", &cli.db)
        .env("FLOWREPLAY_CONFIG", &cli.config)
        .status()
        .with_context(|| format!("could not run {}", command[0]))?;
    Ok(status.code().map_or(1, |c| c as u8))
}
