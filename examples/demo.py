"""One-command demo: record, replay, break the agent, diff.

Usage (from the repo root): python examples/demo.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = str(ROOT / "examples" / "agent.py")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        env = os.environ | {
            "FLOWREPLAY_DB": str(Path(tmp) / "traces.db"),
            "FLOWREPLAY_CONFIG": str(ROOT / "flowreplay.toml"),
        }
        cli = ["cargo", "run", "--quiet", "--"]
        replay = [*cli, "replay", "checkout-flow", "--", sys.executable, AGENT]
        steps = [
            ("Record", [*cli, "record", "checkout-flow", "--", sys.executable, AGENT, "record"], 0),
            ("Replay, same decisions", [*replay, "replay"], 0),
            ("Replay, the agent now orders 3", [*replay, "replay", "--changed"], 1),
            ("Diff", [*cli, "diff", "checkout-flow", "checkout-flow@replay"], 1),
        ]
        for title, command, expected in steps:
            print(f"\n== {title}", flush=True)
            code = subprocess.run(command, cwd=ROOT, env=env).returncode
            if code != expected:
                sys.exit(f"demo failed: exit code {code}, expected {expected}")


if __name__ == "__main__":
    main()
