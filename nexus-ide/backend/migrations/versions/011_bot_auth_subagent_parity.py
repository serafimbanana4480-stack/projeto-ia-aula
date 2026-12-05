"""Bring the bot, auth and subagent tables into the Alembic chain.

Revision ID: 011_bot_auth_subagent_parity
Revises: 010_session_gc_and_observability
Create Date: 2026-12-05

Why this exists
---------------
``backend/persistence/schemas.sql`` is the canonical runtime schema. The
``schema-check`` CI job applies the whole Alembic chain to a fresh database
and compares the result with that file. Several tables that were added
directly to ``schemas.sql`` never received a migration, so the two sources
had drifted:

* ``auth_refresh_exchanges`` and ``auth_revocations``;
* ``bot_profiles``, ``bot_groups``, ``bot_group_members``,
  ``bot_group_messages``, ``bot_group_runs``, ``bot_group_run_tasks`` and
  ``bot_group_run_records``;
* ``subagent_executions``;
* ``whiteboard_entries.user_id`` and ``idx_wb_user_timestamp``.

The DDL below is copied verbatim from ``schemas.sql``. Every statement is
idempotent, so applying this revision to the live database (which already has
these objects) is a no-op, and a fresh ``alembic upgrade head`` converges on
the canonical schema.
"""

from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "011_bot_auth_subagent_parity"
down_revision = "010_session_gc_and_observability"
branch_labels = None
depends_on = None

_TABLES: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS auth_refresh_exchanges (
        refresh_jti           TEXT PRIMARY KEY,
        idempotency_key_hash  TEXT NOT NULL,
        response_ciphertext   TEXT NOT NULL,
        expires_at            REAL NOT NULL,
        created_at            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS auth_revocations (
        revocation_type  TEXT NOT NULL CHECK (revocation_type IN ('token', 'session')),
        credential_hash TEXT NOT NULL,
        expires_at      REAL NOT NULL,
        created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        PRIMARY KEY (revocation_type, credential_hash)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bot_profiles (
        id              TEXT PRIMARY KEY,
        user_id         TEXT NOT NULL,
        session_id      TEXT NOT NULL UNIQUE,
        name            TEXT NOT NULL,
        description     TEXT NOT NULL DEFAULT '',
        instructions    TEXT NOT NULL DEFAULT '',
        provider        TEXT NOT NULL DEFAULT '',
        model           TEXT NOT NULL DEFAULT '',
        archived        INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1)),
        deleted         INTEGER NOT NULL DEFAULT 0 CHECK (deleted IN (0, 1)),
        created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE RESTRICT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bot_groups (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bot_group_members (
        group_id TEXT NOT NULL REFERENCES bot_groups(id) ON DELETE CASCADE,
        bot_id TEXT NOT NULL REFERENCES bot_profiles(id) ON DELETE RESTRICT,
        position INTEGER NOT NULL,
        PRIMARY KEY (group_id, bot_id),
        UNIQUE (group_id, position)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bot_group_messages (
        id TEXT PRIMARY KEY,
        group_id TEXT NOT NULL REFERENCES bot_groups(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'error')),
        content TEXT NOT NULL,
        bot_id TEXT,
        bot_name TEXT,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bot_group_runs (
        id TEXT PRIMARY KEY,
        group_id TEXT NOT NULL REFERENCES bot_groups(id),
        user_id TEXT NOT NULL,
        request TEXT NOT NULL,
        project_root TEXT NOT NULL,
        file_path TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bot_group_run_tasks (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL REFERENCES bot_group_runs(id),
        position INTEGER NOT NULL,
        bot_id TEXT NOT NULL,
        bot_name TEXT NOT NULL,
        provider TEXT NOT NULL,
        model TEXT NOT NULL,
        status TEXT NOT NULL,
        result TEXT,
        error TEXT,
        UNIQUE(run_id, position)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bot_group_run_records (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL REFERENCES bot_group_runs(id),
        task_id TEXT NOT NULL REFERENCES bot_group_run_tasks(id),
        kind TEXT NOT NULL,
        payload TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS subagent_executions (
        parent_session_id TEXT NOT NULL,
        parent_run_id     TEXT NOT NULL,
        task_id           TEXT NOT NULL,
        child_session_id  TEXT NOT NULL UNIQUE,
        child_run_id      TEXT NOT NULL UNIQUE,
        created_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        PRIMARY KEY (parent_run_id, task_id),
        FOREIGN KEY (parent_session_id) REFERENCES sessions(id) ON DELETE CASCADE,
        FOREIGN KEY (parent_run_id) REFERENCES session_runs(id) ON DELETE CASCADE,
        FOREIGN KEY (child_session_id) REFERENCES sessions(id) ON DELETE CASCADE,
        FOREIGN KEY (child_run_id) REFERENCES session_runs(id) ON DELETE CASCADE
    )
    """,
)

_INDEXES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_auth_refresh_exchanges_expiry "
    "ON auth_refresh_exchanges(expires_at)",
    "CREATE INDEX IF NOT EXISTS idx_auth_revocations_expiry "
    "ON auth_revocations(expires_at)",
    "CREATE INDEX IF NOT EXISTS idx_bot_profiles_owner "
    "ON bot_profiles(user_id, deleted, archived, updated_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_bot_groups_owner "
    "ON bot_groups(user_id, updated_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_bot_group_messages "
    "ON bot_group_messages(group_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_bot_group_runs_owner "
    "ON bot_group_runs(user_id, group_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_subagent_executions_parent "
    "ON subagent_executions(parent_session_id, parent_run_id)",
    "CREATE INDEX IF NOT EXISTS idx_wb_user_timestamp "
    "ON whiteboard_entries(user_id, timestamp)",
)


def upgrade() -> None:
    bind = op.get_bind()
    whiteboard_columns = {
        str(row[1]) for row in bind.exec_driver_sql("PRAGMA table_info(whiteboard_entries)")
    }
    if whiteboard_columns and "user_id" not in whiteboard_columns:
        op.execute(
            "ALTER TABLE whiteboard_entries ADD COLUMN user_id TEXT NOT NULL DEFAULT ''"
        )
    for statement in _TABLES:
        op.execute(statement)
    for statement in _INDEXES:
        op.execute(statement)


def downgrade() -> None:
    for statement in (
        "DROP INDEX IF EXISTS idx_wb_user_timestamp",
        "DROP INDEX IF EXISTS idx_subagent_executions_parent",
        "DROP INDEX IF EXISTS idx_bot_group_runs_owner",
        "DROP INDEX IF EXISTS idx_bot_group_messages",
        "DROP INDEX IF EXISTS idx_bot_groups_owner",
        "DROP INDEX IF EXISTS idx_bot_profiles_owner",
        "DROP INDEX IF EXISTS idx_auth_revocations_expiry",
        "DROP INDEX IF EXISTS idx_auth_refresh_exchanges_expiry",
        "DROP TABLE IF EXISTS subagent_executions",
        "DROP TABLE IF EXISTS bot_group_run_records",
        "DROP TABLE IF EXISTS bot_group_run_tasks",
        "DROP TABLE IF EXISTS bot_group_runs",
        "DROP TABLE IF EXISTS bot_group_messages",
        "DROP TABLE IF EXISTS bot_group_members",
        "DROP TABLE IF EXISTS bot_groups",
        "DROP TABLE IF EXISTS bot_profiles",
        "DROP TABLE IF EXISTS auth_revocations",
        "DROP TABLE IF EXISTS auth_refresh_exchanges",
    ):
        op.execute(statement)
