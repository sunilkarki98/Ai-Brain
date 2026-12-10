"""SQLite conversation archive with immutable source versions and FTS5 search."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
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
def _connection(path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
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

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path).expanduser() if path is not None else default_database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _connection(self.path) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    def import_conversation(
        self,
        conversation: ArchivedConversation,
        *,
        source_name: str | None = None,
    ) -> bool:
        raw_json = _canonical_json(conversation.raw_data)
        content_hash = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()
        imported_at = __import__("datetime").datetime.now(__import__("datetime").UTC).isoformat()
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
                connection.execute(
                    """
                    INSERT INTO messages_fts (conversation_id, message_id, title, role, content)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (conversation_id, message_id, conversation.title, message.role, message.content),
                )
        return True

    def search(self, query: str, limit: int = 30) -> list[dict[str, Any]]:
        tokens = re.findall(r"[\w'-]+", query, flags=re.UNICODE)
        if not tokens:
            return []
        match_expression = " AND ".join('"' + token.replace('"', '""') + '"' for token in tokens)
        bounded_limit = max(1, min(int(limit), 200))
        with _connection(self.path) as connection:
            rows = connection.execute(
                """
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
                WHERE messages_fts MATCH ?
                ORDER BY score
                LIMIT ?
                """,
                (match_expression, bounded_limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def stats(self) -> dict[str, int]:
        with _connection(self.path) as connection:
            conversations = connection.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
            messages = connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            versions = connection.execute("SELECT COUNT(*) FROM source_versions").fetchone()[0]
        return {
            "conversations": int(conversations),
            "messages": int(messages),
            "source_versions": int(versions),
        }

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(int(limit), 500))
        with _connection(self.path) as connection:
            rows = connection.execute(
                """
                SELECT id, provider, external_id, title, created_at, updated_at, imported_at
                FROM conversations
                ORDER BY COALESCE(updated_at, imported_at) DESC
                LIMIT ?
                """,
                (bounded_limit,),
            ).fetchall()
        return [dict(row) for row in rows]
