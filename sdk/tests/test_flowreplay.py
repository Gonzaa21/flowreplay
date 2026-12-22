import json
from pathlib import Path

import pytest

from flowreplay import (
    ReplayMismatch,
    ToolError,
    record_session,
    record_tool,
    replay_session,
)
from flowreplay.matching import matches

CASES = json.loads((Path(__file__).parents[2] / "tests" / "matching_cases.json").read_text())
executed = []


def remember(state, args, result):
    state.setdefault("items", []).append(args["item"])


@record_tool(effect=remember)
def add(item: str) -> int:
    executed.append(item)
    if item == "boom":
        raise ValueError("boom")
    return len(executed)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in ("FLOWREPLAY_MODE", "FLOWREPLAY_RUN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FLOWREPLAY_DB", str(tmp_path / "traces.db"))
    monkeypatch.setenv("FLOWREPLAY_CONFIG", str(tmp_path / "flowreplay.toml"))
    executed.clear()


def record(*items):
    with record_session("flow"):
        for item in items:
            add(item)
    executed.clear()


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_matching(case):
    assert matches(case["config"], "t", case["a"], case["b"]) == case["match"]


def test_replay_does_not_execute_tools():
    record("a", "b")
    with replay_session("flow") as session:
        assert [add("a"), add("b")] == [1, 2]
        session.assert_calls([("add", {"item": "a"}), ("add", {"item": "b"})])
        assert session.state["items"] == ["a", "b"]
    assert executed == []


@pytest.mark.parametrize("calls", [["a"], ["a", "b", "c"], ["b", "a"], ["a", "z"]])
def test_replay_fails_on_divergence(calls):
    record("a", "b")
    with pytest.raises(ReplayMismatch):
        with replay_session("flow"):
            for item in calls:
                try:
                    add(item)
                except ReplayMismatch:
                    pass  # an agent that swallows errors must still fail
    assert executed == []


def test_recorded_errors_are_replayed():
    with record_session("flow"):
        with pytest.raises(ValueError):
            add("boom")
    executed.clear()
    with replay_session("flow"):
        with pytest.raises(ToolError, match="boom"):
            add("boom")
    assert executed == []


def test_missing_recording():
    with pytest.raises(LookupError):
        with replay_session("nope"):
            pass
