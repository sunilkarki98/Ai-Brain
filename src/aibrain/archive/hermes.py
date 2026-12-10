"""Read-only importer for Hermes Agent's canonical SQLite session store."""

from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aibrain.archive.models import ArchivedConversation, ArchivedMessage
from aibrain.archive.store import ArchiveStore


SESSION_FIELDS = (
    "id",
    "source",
    "model",
    "parent_session_id",
    "started_at",
    "ended_at",
    "end_reason",
    "title",
    "profile_name",
    "archived",
    "auto_archived",
)
MESSAGE_FIELDS = (
    "id",
    "session_id",
    "role",
    "content",
    "tool_call_id",
    "tool_calls",
    "tool_name",
    "timestamp",
    "active",
    "compacted",
    "message_uid",
    "finish_reason",
)


def hermes_home() -> Path:
    """Resolve the conventional Hermes home; explicit profiles should set HERMES_HOME."""
    configured = os.environ.get("HERMES_HOME", "").strip()
    if configured:
        return Path(os.path.expandvars(configured)).expanduser()

    suffix = os.environ.get("HERMES_DATA_DIR_SUFFIX", "")
    if sys.platform == "win32":
        local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
        root = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return root / ("hermes" + suffix)
    return Path.home() / (".hermes" + suffix)


def hermes_state_db_path(explicit_path: str | Path | None = None) -> Path:
    """Return the state.db path, honoring an explicit path before HERMES_HOME."""
    if explicit_path is not None:
        path = Path(explicit_path).expanduser()
        return path if path.name == "state.db" or path.suffix else path / "state.db"
    return hermes_home() / "state.db"


def _iso_timestamp(value: Any) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=UTC).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _connect_read_only(path: Path) -> sqlite3.Connection:
    """Open the source with SQLite's read-only URI mode; never create or migrate it."""
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(row["name"]) for row in rows}


def _available_fields(columns: set[str], allowed: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(field for field in allowed if field in columns)


def _select_session_rows(
    connection: sqlite3.Connection,
    session_id: str,
    session_columns: set[str],
    message_columns: set[str],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    session_fields = _available_fields(session_columns, SESSION_FIELDS)
    message_fields = _available_fields(message_columns, MESSAGE_FIELDS)
    if "id" not in session_fields:
        raise ValueError("Hermes sessions table does not contain the required id column")
    required_messages = {"id", "session_id", "role", "content", "timestamp"}
    if not required_messages.issubset(message_columns):
        missing = ", ".join(sorted(required_messages - message_columns))
        raise ValueError(f"Hermes messages table is missing required column(s): {missing}")

    session_sql = ", ".join(f'"{field}"' for field in session_fields)
    session_row = connection.execute(
        f'SELECT {session_sql} FROM sessions WHERE id = ?',
        (session_id,),
    ).fetchone()
    if session_row is None:
        raise ValueError(f"Hermes session not found: {session_id}")

    message_sql = ", ".join(f'"{field}"' for field in message_fields)
    active_filter = " AND COALESCE(active, 1) = 1" if "active" in message_columns else ""
    rows = connection.execute(
        f'SELECT {message_sql} FROM messages WHERE session_id = ?{active_filter} ORDER BY id',
        (session_id,),
    ).fetchall()
    # System messages and provider-specific reasoning sidecars are intentionally
    # not part of the normalized conversation archive.
    row_dicts = [dict(row) for row in rows]
    visible = [
        row
        for row in row_dicts
        if row["role"] in {"user", "assistant", "tool"}
        and (
            row["content"] is not None
            or row.get("tool_calls")
            or row.get("tool_call_id")
            or row.get("tool_name")
        )
    ]
    return dict(session_row), visible


def _to_conversation(
    session: dict[str, Any],
    raw_messages: list[dict[str, Any]],
) -> ArchivedConversation:
    session_id = str(session["id"])
    messages: list[ArchivedMessage] = []
    raw_for_archive: list[dict[str, Any]] = []

    for sequence, row in enumerate(raw_messages):
        message_uid = row.get("message_uid")
        message_id = str(message_uid).strip() if isinstance(message_uid, str) and message_uid.strip() else str(row["id"])
        content = row.get("content")
        content_text = content if isinstance(content, str) else ""
        metadata = {
            key: row.get(key)
            for key in ("tool_call_id", "tool_calls", "tool_name", "message_uid", "compacted", "finish_reason")
            if row.get(key) is not None
        }
        messages.append(
            ArchivedMessage(
                external_id=message_id,
                sequence=sequence,
                role=str(row["role"]),
                content=content_text,
                created_at=_iso_timestamp(row.get("timestamp")),
                metadata=metadata,
            )
        )
        raw_for_archive.append(
            {
                "id": row.get("id"),
                "message_uid": row.get("message_uid"),
                "role": row.get("role"),
                "content": content_text,
                "tool_call_id": row.get("tool_call_id"),
                "tool_calls": row.get("tool_calls"),
                "tool_name": row.get("tool_name"),
                "timestamp": row.get("timestamp"),
                "compacted": row.get("compacted"),
                "finish_reason": row.get("finish_reason"),
            }
        )

    created_at = _iso_timestamp(session.get("started_at"))
    updated_at = _iso_timestamp(session.get("ended_at"))
    if raw_messages:
        last_message_time = _iso_timestamp(raw_messages[-1].get("timestamp"))
        updated_at = last_message_time or updated_at

    title = session.get("title")
    if not isinstance(title, str) or not title.strip():
        title = f"Hermes session {session_id[:12]}"

    metadata = {
        key: session.get(key)
        for key in (
            "source",
            "model",
            "parent_session_id",
            "end_reason",
            "profile_name",
            "archived",
            "auto_archived",
        )
        if session.get(key) is not None
    }
    raw_data = {
        "source_format": "hermes-state-db",
        "session": session,
        "messages": raw_for_archive,
        "filter": "active messages only; system roles and reasoning sidecars excluded",
    }
    return ArchivedConversation(
        provider="hermes",
        external_id=session_id,
        title=title.strip(),
        created_at=created_at,
        updated_at=updated_at,
        metadata=metadata,
        raw_data=raw_data,
        messages=tuple(messages),
    )


def import_hermes_sessions(
    store: ArchiveStore,
    *,
    source_db: str | Path | None = None,
    session_ids: list[str] | None = None,
) -> dict[str, int]:
    """Import active Hermes conversation rows into AI Brain without writing to state.db."""
    path = hermes_state_db_path(source_db)
    if not path.is_file():
        raise FileNotFoundError(f"Hermes session database not found: {path}")

    requested = list(dict.fromkeys(session_ids or []))
    imported = 0
    unchanged = 0
    messages_total = 0

    with closing(_connect_read_only(path)) as connection:
        tables = {
            str(row["name"])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if not {"sessions", "messages"}.issubset(tables):
            raise ValueError("Hermes state.db does not contain the expected sessions and messages tables")

        session_columns = _table_columns(connection, "sessions")
        message_columns = _table_columns(connection, "messages")
        if "session_id" not in message_columns:
            raise ValueError("Hermes messages table does not contain the required session_id column")

        if requested:
            session_order = list(requested)
        else:
            # Session ids are read first; one conversation is materialized at a time
            # so a large history does not require holding every message in memory.
            session_order = [
                str(row["id"])
                for row in connection.execute(
                    "SELECT id FROM sessions WHERE id IN "
                    "(SELECT DISTINCT session_id FROM messages) ORDER BY started_at DESC"
                    if "started_at" in session_columns
                    else "SELECT id FROM sessions WHERE id IN "
                    "(SELECT DISTINCT session_id FROM messages) ORDER BY id DESC"
                )
            ]

        for session_id in session_order:
            session, raw_messages = _select_session_rows(
                connection, session_id, session_columns, message_columns
            )
            if not raw_messages:
                continue
            conversation = _to_conversation(session, raw_messages)
            changed = store.import_conversation(conversation, source_name=path.name)
            if changed:
                imported += 1
            else:
                unchanged += 1
            messages_total += len(raw_messages)

    return {
        "total_sessions": imported + unchanged,
        "inserted_or_updated": imported,
        "unchanged": unchanged,
        "active_messages_seen": messages_total,
    }
