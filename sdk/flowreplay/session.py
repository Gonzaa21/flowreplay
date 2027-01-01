"""The `record_tool` decorator and record/replay sessions."""

import functools
import inspect
import json
import os
import sys
import threading
import time
from contextlib import contextmanager

from .matching import load_config, matches, same
from .store import Store

# A plain global, not a context variable: agent frameworks often run tools in
# worker threads, and a tool that misses the session would execute for real.
_active = None
# Set by a replay and only cleared by a recording: after a replay, calling a tool
# outside a session fails instead of executing for real.
_replaying = False
# Marks "this thread is already running a tool", so nested tools are not recorded.
_local = threading.local()
# Names of the decorated tools, so that forbid() can reject typos.
_tools: set[str] = set()


class ReplayMismatch(AssertionError):
    """The agent did something different from the recording."""


class UnrecordedCall(ReplayMismatch):
    """The agent made a call that has no matching recording."""


class ForbiddenCall(ReplayMismatch):
    """The agent tried to call a tool that the session forbids."""


class ToolError(Exception):
    """A recorded tool error, raised again during replay."""


class Session:
    def __init__(self, name: str, mode: str, store: Store, run: str | None = None):
        self.mode = mode
        self.calls: list[tuple[str, dict]] = []  # what the agent did, in order
        self.state: dict = {}  # in-memory replica for stateful tools
        self.problems: list[str] = []
        self._failure: type[ReplayMismatch] = ReplayMismatch  # raised on exit
        self._forbidden: set[str] = set()
        self._store = store
        self._config = load_config()
        self._recorded = []
        if mode == "replay":
            baseline, started, self._recorded = store.recording(name, run)
            print(f"flowreplay: replaying {name!r} from run {baseline} ({started})", file=sys.stderr)
        self._used: set[int] = set()
        self._lock = threading.Lock()
        run_name = f"{name}@replay" if mode == "replay" else name
        self.run_id = store.create_run(run_name, mode)

    def forbid(self, *tools: str) -> None:
        """Fail any later attempt to call these tools. They are not executed."""
        unknown = sorted(set(tools) - _tools)
        if unknown:
            raise ValueError(f"cannot forbid unknown tools: {', '.join(unknown)}")
        self._forbidden.update(tools)

    def _reject(self, tool: str) -> None:
        message = f"call to forbidden tool {tool}"
        self.problems.append(message)
        self._failure = ForbiddenCall
        raise ForbiddenCall(message)

    def call(self, tool: str, args: dict, execute, effect, encoder, decoder):
        encoded = json.dumps(args, default=encoder)
        args = json.loads(encoded)
        with self._lock:
            self.calls.append((tool, args))
            seq = len(self.calls)
            if tool in self._forbidden:
                self._store.add_step(self.run_id, seq, tool, encoded, None, "forbidden tool", 0)
                self._reject(tool)
            if self.mode == "replay":
                return self._replay(seq, tool, encoded, args, effect, decoder)
        # Outside the lock, so that tools can run in parallel.
        return self._record(seq, tool, encoded, args, execute, effect, encoder)

    def _record(self, seq, tool, encoded, args, execute, effect, encoder):
        start = time.perf_counter()
        result = text = error = None
        _local.in_tool = True
        try:
            result = execute()
            try:
                text = json.dumps(result, default=encoder)
            except (TypeError, ValueError) as exc:
                message = (
                    f"{tool} already ran, but its result cannot be saved: {exc}. "
                    "Pass record_tool(encoder=...)"
                )
                self.problems.append(message)
                raise TypeError(message) from exc
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            _local.in_tool = False
            elapsed = int((time.perf_counter() - start) * 1000)
            with self._lock:
                self._store.add_step(self.run_id, seq, tool, encoded, text, error, elapsed)
        if effect:
            with self._lock:
                effect(self.state, args, json.loads(text))
        return result

    def _replay(self, seq, tool, encoded, args, effect, decoder):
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
            return decoder(step["result"]) if decoder else step["result"]

        message = f"call #{seq} {tool}({encoded}) has no matching recording"
        self.problems.append(message)
        if self._failure is ReplayMismatch:
            self._failure = UnrecordedCall
        self._store.add_step(self.run_id, seq, tool, encoded, None, "no matching recording", 0)
        raise UnrecordedCall(message)

    def assert_calls(self, expected: list[tuple[str, dict]], *, exact: bool = False) -> None:
        """Check tools and order.
    
        By default only the listed argument fields are compared. With exact=True,
        every argument must be listed, including defaults and ignored fields.
        Values follow the configured matching mode (strict or fuzzy).
        """
        fuzzy = self._config.get("matching", {}).get("mode") == "fuzzy"
        ok = len(expected) == len(self.calls) and all(
            tool == actual_tool
            and (not exact or fields.keys() == actual.keys())
            and all(k in actual and same(actual[k], v, fuzzy) for k, v in fields.items())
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
def _session(name: str, mode: str, run: str | None = None):
    global _active, _replaying
    if _active is not None:
        raise RuntimeError("a flowreplay session is already active")
    name = os.environ.get("FLOWREPLAY_RUN", name)
    mode = os.environ.get("FLOWREPLAY_MODE", mode)
    if mode not in ("record", "replay"):
        raise ValueError(f"unknown mode: {mode}")
    _replaying = mode == "replay"
    run = os.environ.get("FLOWREPLAY_BASELINE", run)

    store = Store()
    try:
        session = Session(name, mode, store, run)
        _active = session
        status = "failed"
        try:
            yield session
            # Reported here too, in case the agent swallowed the exception.
            problems = session.problems + session._missing()
            if problems:
                raise session._failure("\n".join(problems))
            status = "ok"
        finally:
            _active = None
            store.finish_run(session.run_id, status)
    finally:
        store.close()


def record_session(name: str):
    """Run tools for real and save every call."""
    return _session(name, "record")


def replay_session(name: str, run: str | None = None):
    """Serve tool results from the recording; tools are never executed.

    `run` pins a recorded run id. By default the latest successful one is used.
    """
    return _session(name, "replay", run)


def record_tool(func=None, *, effect=None, encoder=None, decoder=None):
    """Mark a function as a tool.

    `effect(state, args, result)` mirrors a tool's mutation into `session.state`.
    `encoder(value)` turns non-JSON values into JSON ones (`json.dumps(default=)`).
    `decoder(result)` rebuilds the object the agent expects during replay.
    """
    if func is None:
        return functools.partial(
            record_tool, effect=effect, encoder=encoder, decoder=decoder
        )
    if inspect.iscoroutinefunction(func):
        raise TypeError("async tools are not supported yet")
    signature = inspect.signature(func)
    _tools.add(func.__name__)

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if getattr(_local, "in_tool", False):
            if _active is not None and func.__name__ in _active._forbidden:
                _active._reject(func.__name__)
            return func(*args, **kwargs)
        session = _active
        if session is None:
            if _replaying or os.environ.get("FLOWREPLAY_MODE") == "replay":
                raise RuntimeError(f"{func.__name__} called outside a session during replay")
            return func(*args, **kwargs)
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        return session.call(
            func.__name__,
            dict(bound.arguments),
            lambda: func(*args, **kwargs),
            effect,
            encoder,
            decoder,
        )

    return wrapper