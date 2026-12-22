"""The `record_tool` decorator and record/replay sessions."""

import functools
import inspect
import json
import os
import threading
import time
from contextlib import contextmanager

from .matching import load_config, matches, same
from .store import Store

# A plain global, not a context variable: agent frameworks often run tools in
# worker threads, and a tool that misses the session would execute for real.
_active = None


class ReplayMismatch(AssertionError):
    """The agent did something different from the recording."""


class ToolError(Exception):
    """A recorded tool error, raised again during replay."""


class Session:
    def __init__(self, name: str, mode: str, store: Store):
        self.mode = mode
        self.calls: list[tuple[str, dict]] = []  # what the agent did, in order
        self.state: dict = {}  # in-memory replica for stateful tools
        self.problems: list[str] = []
        self._store = store
        self._config = load_config()
        self._recorded = store.recording(name) if mode == "replay" else []
        self._used: set[int] = set()
        self._lock = threading.Lock()
        run_name = f"{name}@replay" if mode == "replay" else name
        self.run_id = store.create_run(run_name, mode)

    def call(self, tool: str, args: dict, execute, effect):
        with self._lock:
            encoded = json.dumps(args)
            args = json.loads(encoded)
            self.calls.append((tool, args))
            seq = len(self.calls)
            if self.mode == "record":
                return self._record(seq, tool, encoded, args, execute, effect)
            return self._replay(seq, tool, encoded, args, effect)

    def _record(self, seq, tool, encoded, args, execute, effect):
        start = time.perf_counter()
        result = text = error = None
        try:
            result = execute()
            text = json.dumps(result)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            elapsed = int((time.perf_counter() - start) * 1000)
            self._store.add_step(self.run_id, seq, tool, encoded, text, error, elapsed)
        if effect:
            effect(self.state, args, json.loads(text))
        return result

    def _replay(self, seq, tool, encoded, args, effect):
        for index, step in enumerate(self._recorded):
            if index in self._used or step["tool"] != tool:
                continue
            if not matches(self._config, tool, step["args"], args):
                continue
            if index != seq - 1:
                self.problems.append(f"call #{seq} {tool} was recorded as #{index + 1}")
            self._used.add(index)
            error = step["error"]
            text = None if error else json.dumps(step["result"])
            self._store.add_step(self.run_id, seq, tool, encoded, text, error, 0)
            if error:
                raise ToolError(error)
            if effect:
                effect(self.state, args, step["result"])
            return step["result"]

        message = f"call #{seq} {tool}({encoded}) has no matching recording"
        self.problems.append(message)
        self._store.add_step(self.run_id, seq, tool, encoded, None, "no matching recording", 0)
        raise ReplayMismatch(message)

    def assert_calls(self, expected: list[tuple[str, dict]]) -> None:
        """Check tools and order. Only the listed argument fields are compared."""
        ok = len(expected) == len(self.calls) and all(
            tool == actual_tool
            and all(k in actual and same(actual[k], v) for k, v in fields.items())
            for (tool, fields), (actual_tool, actual) in zip(expected, self.calls)
        )
        if not ok:
            raise AssertionError(f"expected calls {expected}, got {self.calls}")

    def _missing(self) -> list[str]:
        return [
            f"recorded step #{i + 1} {step['tool']} was never called"
            for i, step in enumerate(self._recorded)
            if i not in self._used
        ]


@contextmanager
def _session(name: str, mode: str):
    global _active
    if _active is not None:
        raise RuntimeError("a flowreplay session is already active")
    name = os.environ.get("FLOWREPLAY_RUN", name)
    mode = os.environ.get("FLOWREPLAY_MODE", mode)
    if mode not in ("record", "replay"):
        raise ValueError(f"unknown mode: {mode}")

    store = Store()
    try:
        session = Session(name, mode, store)
        _active = session
        status = "failed"
        try:
            yield session
            # Reported here too, in case the agent swallowed the exception.
            problems = session.problems + session._missing()
            if problems:
                raise ReplayMismatch("\n".join(problems))
            status = "ok"
        finally:
            _active = None
            store.finish_run(session.run_id, status)
    finally:
        store.close()


def record_session(name: str):
    """Run tools for real and save every call."""
    return _session(name, "record")


def replay_session(name: str):
    """Serve tool results from the recording; tools are never executed."""
    return _session(name, "replay")


def record_tool(func=None, *, effect=None):
    """Mark a function as a tool.

    `effect(state, args, result)` mirrors a tool's mutation into `session.state`.
    """
    if func is None:
        return functools.partial(record_tool, effect=effect)
    if inspect.iscoroutinefunction(func):
        raise TypeError("async tools are not supported yet")
    signature = inspect.signature(func)

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        session = _active
        if session is None:
            if os.environ.get("FLOWREPLAY_MODE") == "replay":
                raise RuntimeError(f"{func.__name__} called outside a session during replay")
            return func(*args, **kwargs)
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        return session.call(
            func.__name__,
            dict(bound.arguments),
            lambda: func(*args, **kwargs),
            effect,
        )

    return wrapper
