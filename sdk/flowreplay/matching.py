"""Argument comparison rules. Mirrors `src/matching.rs`."""

import os
import tomllib
from pathlib import Path
import sys

def load_config(path: str | None = None) -> dict:
    """A missing file means the defaults: strict, compare everything."""
    file = Path(path or os.environ.get("FLOWREPLAY_CONFIG", "flowreplay.toml"))
    if not file.exists():
        print(f"flowreplay: warning: {file} not found; using strict matching", file=sys.stderr)
        return {}
    with file.open("rb") as handle:
        return tomllib.load(handle)


def matches(config: dict, tool: str, recorded: dict, actual: dict) -> bool:
    matching = config.get("matching", {})
    mode = matching.get("mode", "strict")
    if mode not in ("strict", "fuzzy"):
        raise ValueError(f"unknown matching mode: {mode}")
    fuzzy = mode == "fuzzy"
    rules = matching.get("tools", {}).get(tool, {})

    if fuzzy and rules.get("required"):
        keys = set(rules["required"])
    else:
        keys = (recorded.keys() | actual.keys()) - set(rules.get("ignore", []))

    for key in keys:
        if (key in recorded) != (key in actual):
            return False
        if key in recorded and not same(recorded[key], actual[key], fuzzy):
            return False
    return True


def same(a, b, fuzzy: bool = False) -> bool:
    # In Python True == 1, which would hide a real change.
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if fuzzy and isinstance(a, str) and isinstance(b, str):
        return " ".join(a.split()).lower() == " ".join(b.split()).lower()
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y, fuzzy) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k], fuzzy) for k in a)
    return a == b
