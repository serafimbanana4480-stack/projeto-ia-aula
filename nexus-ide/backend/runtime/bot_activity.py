"""Auditable, process-local operational states for bot identities.

Bot identity is durable; its current activity is intentionally runtime state.
When the backend stops, every bot is OFFLINE (the API says so) and a restart
must not fake a generation that no longer exists.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class BotState(StrEnum):
    OFFLINE = "OFFLINE"
    IDLE = "IDLE"
    SLEEPING = "SLEEPING"
    QUEUED = "QUEUED"
    STARTING = "STARTING"
    PLANNING = "PLANNING"
    GENERATING = "GENERATING"
    WORKING = "WORKING"
    TOOL_RUNNING = "TOOL_RUNNING"
    DELEGATING = "DELEGATING"
    WAITING_AGENT = "WAITING_AGENT"
    WAITING_RESOURCE = "WAITING_RESOURCE"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    REVIEWING = "REVIEWING"
    RETRYING = "RETRYING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    RECOVERING = "RECOVERING"


TERMINAL_STATES = frozenset({
    BotState.IDLE, BotState.COMPLETED, BotState.FAILED, BotState.CANCELLED,
    BotState.OFFLINE, BotState.SLEEPING, BotState.PAUSED,
})
ACTIVE_STATES = frozenset({
    BotState.QUEUED, BotState.STARTING, BotState.PLANNING, BotState.GENERATING,
    BotState.WORKING, BotState.TOOL_RUNNING, BotState.DELEGATING,
    BotState.WAITING_AGENT, BotState.WAITING_RESOURCE, BotState.WAITING_APPROVAL,
    BotState.REVIEWING, BotState.RETRYING, BotState.RECOVERING,
})

_ALLOWED: dict[BotState, frozenset[BotState]] = {
    BotState.OFFLINE: frozenset({BotState.IDLE, BotState.OFFLINE}),
    BotState.IDLE: frozenset({BotState.QUEUED, BotState.STARTING, BotState.SLEEPING, BotState.OFFLINE}),
    BotState.SLEEPING: frozenset({BotState.QUEUED, BotState.STARTING, BotState.IDLE, BotState.OFFLINE}),
    BotState.QUEUED: frozenset({BotState.STARTING, BotState.IDLE, BotState.CANCELLED, BotState.WAITING_RESOURCE, BotState.OFFLINE}),
    BotState.STARTING: frozenset({BotState.PLANNING, BotState.GENERATING, BotState.WORKING, BotState.RETRYING, BotState.FAILED, BotState.CANCELLED, BotState.IDLE}),
    BotState.PLANNING: frozenset({BotState.GENERATING, BotState.WORKING, BotState.DELEGATING, BotState.WAITING_AGENT, BotState.WAITING_RESOURCE, BotState.WAITING_APPROVAL, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.GENERATING: frozenset({BotState.GENERATING, BotState.TOOL_RUNNING, BotState.REVIEWING, BotState.DELEGATING, BotState.WAITING_APPROVAL, BotState.RETRYING, BotState.COMPLETED, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.WORKING: frozenset({BotState.GENERATING, BotState.TOOL_RUNNING, BotState.REVIEWING, BotState.DELEGATING, BotState.WAITING_APPROVAL, BotState.RETRYING, BotState.COMPLETED, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.TOOL_RUNNING: frozenset({BotState.GENERATING, BotState.WORKING, BotState.TOOL_RUNNING, BotState.WAITING_APPROVAL, BotState.RETRYING, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.DELEGATING: frozenset({BotState.WAITING_AGENT, BotState.GENERATING, BotState.WORKING, BotState.REVIEWING, BotState.COMPLETED, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.WAITING_AGENT: frozenset({BotState.GENERATING, BotState.WORKING, BotState.REVIEWING, BotState.COMPLETED, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.WAITING_RESOURCE: frozenset({BotState.STARTING, BotState.QUEUED, BotState.GENERATING, BotState.WORKING, BotState.CANCELLED, BotState.FAILED, BotState.PAUSED}),
    BotState.WAITING_APPROVAL: frozenset({BotState.GENERATING, BotState.WORKING, BotState.TOOL_RUNNING, BotState.REVIEWING, BotState.COMPLETED, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.REVIEWING: frozenset({BotState.COMPLETED, BotState.GENERATING, BotState.WORKING, BotState.RETRYING, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.RETRYING: frozenset({BotState.STARTING, BotState.GENERATING, BotState.WORKING, BotState.QUEUED, BotState.COMPLETED, BotState.FAILED, BotState.CANCELLED, BotState.PAUSED}),
    BotState.PAUSED: frozenset({BotState.STARTING, BotState.GENERATING, BotState.WORKING, BotState.IDLE, BotState.CANCELLED, BotState.FAILED, BotState.QUEUED}),
    BotState.COMPLETED: frozenset({BotState.IDLE, BotState.QUEUED, BotState.STARTING, BotState.SLEEPING, BotState.OFFLINE}),
    BotState.FAILED: frozenset({BotState.IDLE, BotState.RETRYING, BotState.QUEUED, BotState.STARTING, BotState.SLEEPING, BotState.OFFLINE}),
    BotState.CANCELLED: frozenset({BotState.IDLE, BotState.QUEUED, BotState.STARTING, BotState.SLEEPING, BotState.OFFLINE}),
    BotState.RECOVERING: frozenset({BotState.STARTING, BotState.QUEUED, BotState.IDLE, BotState.FAILED, BotState.CANCELLED, BotState.OFFLINE}),
}

_LOCK = threading.RLock()
_STATES: dict[str, dict[str, Any]] = {}
_EVENTS: dict[str, deque[dict[str, Any]]] = {}
_MAX_EVENTS = 20


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def set_state(
    bot_id: str, state: BotState, *, detail: str = "", run_id: str = "",
    task_id: str = "", model: str = "",
) -> dict[str, Any]:
    """Apply one validated transition and append it to the bot's ring log."""
    if not bot_id:
        raise ValueError("bot_id is required")
    now = _now()
    with _LOCK:
        current = _STATES.get(bot_id)
        previous = BotState(current["state"]) if current else BotState.IDLE
        if (
            state != previous
            and state not in _ALLOWED.get(previous, frozenset())
            and state not in {BotState.IDLE, BotState.OFFLINE}
        ):
            raise ValueError(f"invalid bot transition {previous} -> {state}")
        entry = {
            "bot_id": bot_id,
            "state": state.value,
            "previous": previous.value,
            "detail": detail,
            "run_id": run_id,
            "task_id": task_id,
            "model": model,
            "since": now,
            "updated_at": now,
            "timestamp": time.time(),
        }
        _STATES[bot_id] = entry
        _EVENTS.setdefault(bot_id, deque(maxlen=_MAX_EVENTS)).append(
            {"state": state.value, "detail": detail, "run_id": run_id, "task_id": task_id, "at": now}
        )
        return dict(entry)


def safe_set_state(bot_id: str, state: BotState, **fields: Any) -> None:
    """Runtime hooks must never fail a turn because a transition was skipped."""
    try:
        set_state(bot_id, state, **fields)
    except ValueError:
        logger.debug("Skipped bot state transition for %s -> %s", bot_id, state, exc_info=True)


def get_state(bot_id: str) -> dict[str, Any]:
    with _LOCK:
        entry = _STATES.get(bot_id)
        if entry is None:
            return {
                "bot_id": bot_id, "state": BotState.IDLE.value,
                "previous": BotState.IDLE.value, "detail": "", "run_id": "",
                "task_id": "", "model": "", "since": None, "updated_at": None,
                "timestamp": 0.0,
            }
        return dict(entry)


def snapshot(bot_ids: list[str] | None = None) -> list[dict[str, Any]]:
    with _LOCK:
        ids = list(bot_ids) if bot_ids is not None else list(_STATES)
        return [get_state(bot_id) for bot_id in ids]


def events(bot_id: str) -> list[dict[str, Any]]:
    with _LOCK:
        return list(_EVENTS.get(bot_id, ()))


def clear(bot_id: str) -> None:
    with _LOCK:
        _STATES.pop(bot_id, None)
        _EVENTS.pop(bot_id, None)


def reset() -> None:
    """Test helper."""
    with _LOCK:
        _STATES.clear()
        _EVENTS.clear()
