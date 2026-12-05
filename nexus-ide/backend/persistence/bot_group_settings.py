"""Owner-scoped orchestration settings for a bot group."""

from __future__ import annotations

from typing import Any

from backend.persistence.db import get_db

DEFAULTS: dict[str, Any] = {
    "default_mode": "parallel",
    "max_parallel": 2,
    "max_rounds": 2,
    "coordinator_id": None,
    "local_only": False,
}

MISSION_MODES = ("parallel", "sequential", "debate", "review", "coordinator", "hybrid")


def _row(row: Any) -> dict[str, Any]:
    result = dict(row)
    result["local_only"] = bool(result["local_only"])
    result["coordinator_id"] = result["coordinator_id"] or None
    result.pop("group_id", None)
    return result


def get(user_id: str, group_id: str) -> dict[str, Any] | None:
    with get_db() as conn:
        owned = conn.execute(
            "SELECT 1 FROM bot_groups WHERE id=? AND user_id=?", (group_id, user_id),
        ).fetchone()
        if owned is None:
            return None
        row = conn.execute(
            """SELECT default_mode, max_parallel, max_rounds, coordinator_id,
                      local_only, updated_at
               FROM bot_group_settings WHERE group_id=?""",
            (group_id,),
        ).fetchone()
        if row is None:
            return {**DEFAULTS, "updated_at": None}
        return _row(row)


def upsert(user_id: str, group_id: str, values: dict[str, Any]) -> dict[str, Any] | None:
    with get_db() as conn:
        owned = conn.execute(
            "SELECT 1 FROM bot_groups WHERE id=? AND user_id=?", (group_id, user_id),
        ).fetchone()
        if owned is None:
            return None
        current = conn.execute(
            "SELECT * FROM bot_group_settings WHERE group_id=?", (group_id,),
        ).fetchone()
        merged = {**DEFAULTS, **(_row(current) if current is not None else {}), **values}
        conn.execute(
            """INSERT INTO bot_group_settings
                 (group_id, default_mode, max_parallel, max_rounds, coordinator_id,
                  local_only, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
               ON CONFLICT(group_id) DO UPDATE SET
                 default_mode=excluded.default_mode,
                 max_parallel=excluded.max_parallel,
                 max_rounds=excluded.max_rounds,
                 coordinator_id=excluded.coordinator_id,
                 local_only=excluded.local_only,
                 updated_at=excluded.updated_at""",
            (
                group_id, merged["default_mode"], int(merged["max_parallel"]),
                int(merged["max_rounds"]), merged.get("coordinator_id"),
                1 if merged["local_only"] else 0,
            ),
        )
        row = conn.execute(
            """SELECT default_mode, max_parallel, max_rounds, coordinator_id,
                      local_only, updated_at
               FROM bot_group_settings WHERE group_id=?""",
            (group_id,),
        ).fetchone()
        return _row(row)
