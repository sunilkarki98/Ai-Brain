"""SQLite conversation archive with immutable source versions and FTS5 search."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from datetime import UTC, datetime
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from uuid import NAMESPACE_URL, uuid5

from aibrain.archive.models import ArchivedConversation


SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT,
    updated_at TEXT,
    imported_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    source_name TEXT,
    UNIQUE(provider, external_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    external_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT,
    metadata_json TEXT NOT NULL,
    UNIQUE(conversation_id, external_id),
    UNIQUE(conversation_id, sequence)
);

CREATE TABLE IF NOT EXISTS source_versions (
    provider TEXT NOT NULL,
    external_id TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    source_name TEXT,
    imported_at TEXT NOT NULL,
    PRIMARY KEY(provider, external_id, content_hash)
);

CREATE INDEX IF NOT EXISTS idx_conversations_provider ON conversations(provider);
CREATE INDEX IF NOT EXISTS idx_conversations_updated ON conversations(updated_at);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, sequence);

CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    conversation_id UNINDEXED,
    message_id UNINDEXED,
    title,
    role,
    content
);
"""


def default_database_path() -> Path:
    """Resolve the private local archive path using XDG conventions."""
    data_home = os.environ.get("XDG_DATA_HOME")
    root = Path(data_home).expanduser() if data_home else Path.home() / ".local" / "share"
    return root / "ai-brain" / "archive.sqlite3"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _conversation_id(provider: str, external_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"ai-brain:{provider}:{external_id}"))


@contextmanager
def _connection(path: Path, *, read_only: bool = False) -> Iterator[sqlite3.Connection]:
    if read_only:
        connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
        connection.execute("PRAGMA query_only = ON")
    else:
        connection = sqlite3.connect(path, timeout=10)
        connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 10000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


class ArchiveStore:
    """A small local archive. It never reads or writes provider databases."""

    def __init__(self, path: str | Path | None = None, *, read_only: bool = False) -> None:
        self.path = Path(path).expanduser() if path is not None else default_database_path()
        self.read_only = read_only
        if read_only:
            if not self.path.is_file():
                raise FileNotFoundError(f"AI Brain archive database not found: {self.path}")
            return

        parent_existed = self.path.parent.exists()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name == "posix" and not parent_existed:
            self.path.parent.chmod(0o700)
        with _connection(self.path) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)
        if os.name == "posix":
            self.path.chmod(0o600)

    def _require_writable(self) -> None:
        if self.read_only:
            raise PermissionError("This AI Brain archive handle is read-only")

    def import_conversation(
        self,
        conversation: ArchivedConversation,
        *,
        source_name: str | None = None,
    ) -> bool:
        self._require_writable()
        raw_json = _canonical_json(conversation.raw_data)
        content_hash = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()
        imported_at = datetime.now(UTC).isoformat()
        conversation_id = _conversation_id(conversation.provider, conversation.external_id)

        with _connection(self.path) as connection:
            existing = connection.execute(
                "SELECT content_hash FROM conversations WHERE provider = ? AND external_id = ?",
                (conversation.provider, conversation.external_id),
            ).fetchone()
            if existing is not None and existing["content_hash"] == content_hash:
                return False

            connection.execute(
                """
                INSERT OR IGNORE INTO source_versions
                    (provider, external_id, content_hash, raw_json, source_name, imported_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation.provider,
                    conversation.external_id,
                    content_hash,
                    raw_json,
                    source_name,
                    imported_at,
                ),
            )
            connection.execute(
                """
                INSERT INTO conversations
                    (id, provider, external_id, title, created_at, updated_at,
                     imported_at, content_hash, metadata_json, source_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider, external_id) DO UPDATE SET
                    title = excluded.title,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    imported_at = excluded.imported_at,
                    content_hash = excluded.content_hash,
                    metadata_json = excluded.metadata_json,
                    source_name = excluded.source_name
                """,
                (
                    conversation_id,
                    conversation.provider,
                    conversation.external_id,
                    conversation.title,
                    conversation.created_at,
                    conversation.updated_at,
                    imported_at,
                    content_hash,
                    _canonical_json(conversation.metadata),
                    source_name,
                ),
            )

            connection.execute("DELETE FROM messages_fts WHERE conversation_id = ?", (conversation_id,))
            connection.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
            for message in conversation.messages:
                message_id = str(uuid5(NAMESPACE_URL, f"ai-brain:{conversation_id}:{message.external_id}"))
                connection.execute(
                    """
                    INSERT INTO messages
                        (id, conversation_id, external_id, sequence, role, content, created_at, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        message_id,
                        conversation_id,
                        message.external_id,
                        message.sequence,
                        message.role,
                        message.content,
                        message.created_at,
                        _canonical_json(message.metadata),
                    ),
                )
                # Tool outputs may contain credentials or large machine-generated payloads.
                # Preserve them in the local archive/source version, but keep full-text
                # search restricted to human-visible user/assistant conversation text.
                if message.role in {"user", "assistant"} and message.content.strip():
                    connection.execute(
                        """
                        INSERT INTO messages_fts (conversation_id, message_id, title, role, content)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (conversation_id, message_id, conversation.title, message.role, message.content),
                    )
        return True

    def search(
        self,
        query: str,
        limit: int = 30,
        *,
        provider: str | None = None,
    ) -> list[dict[str, Any]]:
        tokens = re.findall(r"[\w'-]+", query, flags=re.UNICODE)
        if not tokens:
            return []
        match_expression = " AND ".join('"' + token.replace('"', '""') + '"' for token in tokens)
        bounded_limit = max(1, min(int(limit), 200))
        provider_filter = " AND conversations.provider = ?" if provider else ""
        parameters: list[Any] = [match_expression]
        if provider:
            parameters.append(provider)
        parameters.append(bounded_limit)
        with _connection(self.path, read_only=self.read_only) as connection:
            rows = connection.execute(
                f"""
                SELECT
                    messages_fts.conversation_id,
                    messages_fts.message_id,
                    messages_fts.title,
                    messages_fts.role,
                    snippet(messages_fts, 4, '[', ']', ' … ', 24) AS excerpt,
                    bm25(messages_fts) AS score,
                    conversations.provider,
                    conversations.external_id,
                    conversations.updated_at
                FROM messages_fts
                JOIN conversations ON conversations.id = messages_fts.conversation_id
                WHERE messages_fts MATCH ?{provider_filter}
                ORDER BY score
                LIMIT ?
                """,
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def list_memory_candidates(
        self,
        *,
        limit: int = 10,
        conversation_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Return recent conversations with their current ChatGPT message branch.

        MemU accepts at most ten sessions per memorize run. The original archive
        retains every branch; this method selects only the current_node ancestry
        when ChatGPT supplied a resolvable current node, avoiding abandoned
        assistant alternatives being mistaken for accepted decisions.
        """
        if not 1 <= limit <= 10:
            raise ValueError("Memory preparation supports 1 to 10 conversations per run")
        requested = list(dict.fromkeys(conversation_ids or []))
        if len(requested) > 10:
            raise ValueError("At most 10 conversation IDs may be selected")

        with _connection(self.path, read_only=self.read_only) as connection:
            if requested:
                placeholders = ",".join("?" for _ in requested)
                rows = connection.execute(
                    f"""
                    SELECT id, provider, external_id, title, created_at, updated_at, metadata_json
                    FROM conversations
                    WHERE external_id IN ({placeholders})
                    ORDER BY COALESCE(updated_at, imported_at) DESC
                    """,
                    requested,
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT id, provider, external_id, title, created_at, updated_at, metadata_json
                    FROM conversations
                    ORDER BY COALESCE(updated_at, imported_at) DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()

            candidates: list[dict[str, Any]] = []
            for row in rows:
                message_rows = connection.execute(
                    """
                    SELECT external_id, sequence, role, content, created_at, metadata_json
                    FROM messages
                    WHERE conversation_id = ?
                    ORDER BY sequence
                    """,
                    (row["id"],),
                ).fetchall()
                messages = [
                    {
                        "external_id": message["external_id"],
                        "sequence": int(message["sequence"]),
                        "role": message["role"],
                        "content": message["content"],
                        "created_at": message["created_at"],
                        "metadata": json.loads(message["metadata_json"]),
                    }
                    for message in message_rows
                ]
                conversation_metadata = json.loads(row["metadata_json"])
                current_node = conversation_metadata.get("current_node")
                branch_mode = "all_exported_messages"

                if isinstance(current_node, str) and current_node:
                    by_id = {message["external_id"]: message for message in messages}
                    if current_node in by_id:
                        ancestry: list[dict[str, Any]] = []
                        seen: set[str] = set()
                        cursor: str | None = current_node
                        while cursor and cursor in by_id and cursor not in seen:
                            seen.add(cursor)
                            current_message = by_id[cursor]
                            ancestry.append(current_message)
                            parent = current_message["metadata"].get("parent")
                            cursor = parent if isinstance(parent, str) else None
                        if ancestry and (cursor is None or cursor not in by_id):
                            messages = list(reversed(ancestry))
                            branch_mode = "current_node_ancestry"
                        else:
                            messages = []
                            branch_mode = "invalid_current_node_ancestry"
                    else:
                        messages = []
                        branch_mode = "current_node_not_found"

                candidates.append(
                    {
                        "id": row["id"],
                        "provider": row["provider"],
                        "external_id": row["external_id"],
                        "title": row["title"],
                        "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                        "branch_mode": branch_mode,
                        "messages": messages,
                    }
                )

        if requested:
            found = {item["external_id"] for item in candidates}
            missing = [item for item in requested if item not in found]
            if missing:
                raise ValueError("Unknown conversation ID(s): " + ", ".join(missing))
        return candidates[:limit]

    def stats(self) -> dict[str, int]:
        with _connection(self.path, read_only=self.read_only) as connection:
            conversations = connection.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
            messages = connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            versions = connection.execute("SELECT COUNT(*) FROM source_versions").fetchone()[0]
        return {
            "conversations": int(conversations),
            "messages": int(messages),
            "source_versions": int(versions),
        }

    def provider_stats(self) -> list[dict[str, Any]]:
        """Summarize imported providers without exposing source payloads."""
        with _connection(self.path, read_only=self.read_only) as connection:
            rows = connection.execute(
                """
                SELECT
                    conversations.provider,
                    COUNT(DISTINCT conversations.id) AS conversations,
                    COUNT(messages.id) AS messages,
                    SUM(CASE WHEN messages.role IN ('user', 'assistant') AND messages.content != '' THEN 1 ELSE 0 END)
                        AS searchable_messages,
                    MAX(conversations.imported_at) AS last_imported_at
                FROM conversations
                LEFT JOIN messages ON messages.conversation_id = conversations.id
                GROUP BY conversations.provider
                ORDER BY last_imported_at DESC, conversations.provider
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_conversations(
        self,
        limit: int = 50,
        *,
        provider: str | None = None,
    ) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(int(limit), 500))
        provider_filter = "WHERE provider = ?" if provider else ""
        parameters: list[Any] = [provider] if provider else []
        parameters.append(bounded_limit)
        with _connection(self.path, read_only=self.read_only) as connection:
            rows = connection.execute(
                f"""
                SELECT id, provider, external_id, title, created_at, updated_at, imported_at
                FROM conversations
                {provider_filter}
                ORDER BY COALESCE(updated_at, imported_at) DESC
                LIMIT ?
                """,
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def get_conversation(
        self,
        provider: str,
        external_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any] | None:
        """Return normalized, searchable content only—never the raw source export."""
        bounded_limit = max(1, min(int(limit), 500))
        bounded_offset = max(0, int(offset))
        with _connection(self.path, read_only=self.read_only) as connection:
            conversation = connection.execute(
                """
                SELECT id, provider, external_id, title, created_at, updated_at, imported_at, metadata_json
                FROM conversations
                WHERE provider = ? AND external_id = ?
                """,
                (provider, external_id),
            ).fetchone()
            if conversation is None:
                return None

            # The MCP-facing normalized transcript deliberately omits tool messages:
            # tool outputs and call arguments may contain secrets or private payloads.
            total = int(
                connection.execute(
                    """
                    SELECT COUNT(*) FROM messages
                    WHERE conversation_id = ? AND role IN ('user', 'assistant') AND content != ''
                    """,
                    (conversation["id"],),
                ).fetchone()[0]
            )
            rows = connection.execute(
                """
                SELECT external_id, sequence, role, content, created_at
                FROM messages
                WHERE conversation_id = ?
                  AND role IN ('user', 'assistant')
                  AND content != ''
                ORDER BY sequence
                LIMIT ? OFFSET ?
                """,
                (conversation["id"], bounded_limit, bounded_offset),
            ).fetchall()

        return {
            "provider": conversation["provider"],
            "conversation_id": conversation["external_id"],
            "title": conversation["title"],
            "created_at": conversation["created_at"],
            "updated_at": conversation["updated_at"],
            "imported_at": conversation["imported_at"],
            "metadata": json.loads(conversation["metadata_json"]),
            "messages": [
                {
                    "message_id": row["external_id"],
                    "sequence": int(row["sequence"]),
                    "role": row["role"],
                    "content": row["content"],
                    "created_at": row["created_at"],
                }
                for row in rows
            ],
            "total_messages": total,
            "offset": bounded_offset,
            "limit": bounded_limit,
            "has_more": bounded_offset + len(rows) < total,
        }
