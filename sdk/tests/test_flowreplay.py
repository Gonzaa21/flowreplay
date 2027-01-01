import json
from datetime import date
from pathlib import Path

import pytest

from flowreplay import (
    ForbiddenCall,
    ReplayMismatch,
    ToolError,
    UnrecordedCall,
    record_session,
    record_tool,
    replay_session,
)
from flowreplay import session as session_module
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
    monkeypatch.setattr(session_module, "_replaying", False)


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


@record_tool(encoder=date.isoformat, decoder=date.fromisoformat)
def next_day(day: date) -> date:
    executed.append(day)
    return date.fromordinal(day.toordinal() + 1)


@record_tool
def outer(item: str) -> int:
    return add(item)


@record_tool
def unserializable() -> object:
    return object()


def test_tool_outside_session_after_replay_does_not_execute():
    record("a")
    with replay_session("flow"):
        add("a")
    with pytest.raises(RuntimeError):
        add("a")
    assert executed == []


def test_encoder_and_decoder():
    with record_session("flow"):
        next_day(date(2026, 1, 1))
    with replay_session("flow"):
        assert next_day(date(2026, 1, 1)) == date(2026, 1, 2)


def test_nested_tools_record_only_the_outer_one():
    with record_session("flow") as session:
        outer("a")
    assert [tool for tool, _ in session.calls] == ["outer"]


def test_unserializable_result_fails_even_if_swallowed():
    with pytest.raises(ReplayMismatch, match="already ran"):
        with record_session("flow"):
            with pytest.raises(TypeError):
                unserializable()


def test_pinned_and_fallback_recording(capsys):
    with record_session("flow") as first:
        add("a")
    with record_session("flow"):
        add("b")
    with replay_session("flow", run=first.run_id):
        add("a")
    with pytest.raises(RuntimeError):
        with record_session("flow"):
            raise RuntimeError("crash")
    with replay_session("flow"):
        add("b")
    assert "warning: newer recording" in capsys.readouterr().err


def test_assert_calls_follows_fuzzy_mode(tmp_path):
    (tmp_path / "flowreplay.toml").write_text('[matching]\nmode = "fuzzy"\n')
    record("a")
    with replay_session("flow") as session:
        add("A ")
        session.assert_calls([("add", {"item": "a"})])

@pytest.mark.parametrize("rule", ['required = "item"', 'ignored = ["item"]'])
def test_invalid_config_fails_before_any_tool_runs(tmp_path, rule):
    (tmp_path / "flowreplay.toml").write_text(f"[matching.tools.add]\n{rule}\n")
    with pytest.raises(ValueError):
        with record_session("flow"):
            add("a")
    assert executed == []

def test_assert_calls_exact():
    record("a")
    with replay_session("flow") as session:
        add("a")
        session.assert_calls([("add", {"item": "a"})], exact=True)
        with pytest.raises(AssertionError):
            session.assert_calls([("add", {})], exact=True)


@pytest.mark.parametrize("swallow", [False, True])
def test_unrecorded_call(swallow):
    record("a")
    with pytest.raises(UnrecordedCall):
        with replay_session("flow"):
            if swallow:
                with pytest.raises(UnrecordedCall):
                    add("z")
            else:
                add("z")
    assert executed == []


@pytest.mark.parametrize("session_for", [record_session, replay_session])
def test_forbidden_tool_never_runs_and_fails_the_session(session_for):
    record("a")
    with pytest.raises(ForbiddenCall):
        with session_for("flow") as session:
            session.forbid("add")
            with pytest.raises(ForbiddenCall):
                add("a")  # swallowed: the session must fail anyway
    assert executed == []


def test_forbid_applies_to_nested_calls():
    with pytest.raises(ForbiddenCall):
        with record_session("flow") as session:
            session.forbid("add")
            outer("a")
    assert executed == []


def test_forbid_rejects_unknown_tool():
    with record_session("flow") as session:
        with pytest.raises(ValueError):
            session.forbid("ad")