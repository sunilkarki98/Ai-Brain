import json
import sqlite3
from pathlib import Path

import pytest

from aibrain.archive.hermes import (
    _connect_read_only,
    hermes_home,
    hermes_state_db_path,
    import_hermes_sessions,
)
from aibrain.archive.store import ArchiveStore


def make_hermes_db(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE sessions (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                model TEXT,
                parent_session_id TEXT,
                started_at REAL NOT NULL,
                ended_at REAL,
                end_reason TEXT,
                title TEXT,
                profile_name TEXT,
                archived INTEGER DEFAULT 0,
                auto_archived INTEGER DEFAULT 0,
                system_prompt TEXT,
                user_id TEXT
            );

            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT,
                tool_call_id TEXT,
                tool_calls TEXT,
                tool_name TEXT,
                timestamp REAL NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                compacted INTEGER NOT NULL DEFAULT 0,
                message_uid TEXT,
                finish_reason TEXT,
                reasoning TEXT,
                api_content TEXT
            );
            """
        )
        connection.execute(
            """
            INSERT INTO sessions (id, source, model, started_at, title, profile_name, system_prompt, user_id)
            VALUES ('session-1', 'cli', 'test-model', 1700000000, 'Local AI Brain planning', 'default', 'private prompt', 'private-user')
            """
        )
        connection.execute(
            """
            INSERT INTO sessions (id, source, model, started_at, title)
            VALUES ('session-2', 'cli', 'test-model', 1700000100, 'Another conversation')
            """
        )
        connection.executemany(
            """
            INSERT INTO messages
                (session_id, role, content, tool_call_id, tool_calls, tool_name,
                 timestamp, active, compacted, message_uid, reasoning, api_content)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "session-1",
                    "user",
                    "Keep my AI archive on my own machine.",
                    None,
                    None,
                    None,
                    1700000001,
                    1,
                    0,
                    "message-user-1",
                    None,
                    None,
                ),
                (
                    "session-1",
                    "assistant",
                    "Use a local SQLite store.",
                    None,
                    None,
                    None,
                    1700000002,
                    1,
                    0,
                    "message-assistant-1",
                    "hidden reasoning must not be imported",
                    "ephemeral provider content must not be imported",
                ),
                (
                    "session-1",
                    "assistant",
                    "This was an old compacted generation.",
                    None,
                    None,
                    None,
                    1700000003,
                    0,
                    1,
                    "message-old-generation",
                    None,
                    None,
                ),
                (
                    "session-1",
                    "system",
                    "Do not archive private system instructions.",
                    None,
                    None,
                    None,
                    1700000004,
                    1,
                    0,
                    "message-system",
                    None,
                    None,
                ),
                (
                    "session-1",
                    "assistant",
                    None,
                    None,
                    '[{"id":"call_1","type":"function","function":{"name":"search","arguments":"{}"}}]',
                    None,
                    1700000005,
                    1,
                    0,
                    "message-tool-call",
                    None,
                    None,
                ),
                (
                    "session-1",
                    "tool",
                    "Found two useful local-first projects.",
                    "call_1",
                    None,
                    "search",
                    1700000006,
                    1,
                    0,
                    "message-tool-result",
                    None,
                    None,
                ),
                (
                    "session-2",
                    "user",
                    "A different conversation.",
                    None,
                    None,
                    None,
                    1700000101,
                    1,
                    0,
                    "message-user-2",
                    None,
                    None,
                ),
            ],
        )


def test_imports_only_active_visible_hermes_messages_and_is_idempotent(tmp_path):
    source = tmp_path / ".hermes" / "state.db"
    make_hermes_db(source)
    store = ArchiveStore(tmp_path / "archive" / "archive.sqlite3")

    first = import_hermes_sessions(store, source_db=source)
    second = import_hermes_sessions(store, source_db=source)

    assert first == {
        "total_sessions": 2,
        "inserted_or_updated": 2,
        "unchanged": 0,
        "active_messages_seen": 5,
    }
    assert second == {
        "total_sessions": 2,
        "inserted_or_updated": 0,
        "unchanged": 2,
        "active_messages_seen": 5,
    }
    assert store.stats() == {"conversations": 2, "messages": 5, "source_versions": 2}

    result = store.search("local SQLite")
    assert result
    assert result[0]["provider"] == "hermes"


def test_import_preserves_tool_rows_but_excludes_reasoning_and_system_prompts(tmp_path):
    source = tmp_path / "state.db"
    make_hermes_db(source)
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    import_hermes_sessions(store, source_db=source, session_ids=["session-1"])

    candidate = store.list_memory_candidates(limit=10)[0]
    roles = [message["role"] for message in candidate["messages"]]
    assert roles == ["user", "assistant", "assistant", "tool"]
    tool_call = candidate["messages"][2]
    assert tool_call["metadata"]["tool_calls"]
    assert "reasoning" not in tool_call["metadata"]
    assert "private prompt" not in json.dumps(candidate, ensure_ascii=False)
    assert "private-user" not in json.dumps(candidate, ensure_ascii=False)
    assert "hidden reasoning" not in json.dumps(candidate, ensure_ascii=False)
    assert "ephemeral provider content" not in json.dumps(candidate, ensure_ascii=False)
    assert "old compacted generation" not in json.dumps(candidate, ensure_ascii=False)


def test_hermes_state_database_is_opened_read_only(tmp_path):
    source = tmp_path / "state.db"
    make_hermes_db(source)
    store = ArchiveStore(tmp_path / "archive.sqlite3")

    import_hermes_sessions(store, source_db=source, session_ids=["session-1"])

    connection = _connect_read_only(source)
    with pytest.raises(sqlite3.OperationalError):
        connection.execute("UPDATE sessions SET title = 'changed' WHERE id = 'session-1'")
    connection.close()

    with sqlite3.connect(source) as connection:
        title = connection.execute("SELECT title FROM sessions WHERE id = 'session-1'").fetchone()[0]
    assert title == "Local AI Brain planning"


def test_changed_hermes_session_creates_new_source_version(tmp_path):
    source = tmp_path / "state.db"
    make_hermes_db(source)
    store = ArchiveStore(tmp_path / "archive.sqlite3")

    first = import_hermes_sessions(store, source_db=source, session_ids=["session-1"])
    with sqlite3.connect(source) as connection:
        connection.execute(
            """
            INSERT INTO messages
                (session_id, role, content, timestamp, active, compacted, message_uid)
            VALUES ('session-1', 'assistant', 'New answer after the previous import.', 1700000007, 1, 0, 'message-new')
            """
        )
    second = import_hermes_sessions(store, source_db=source, session_ids=["session-1"])

    assert first["inserted_or_updated"] == 1
    assert second["inserted_or_updated"] == 1
    assert store.stats() == {"conversations": 1, "messages": 5, "source_versions": 2}
    assert store.search("New answer")


def test_unknown_requested_hermes_session_fails_clearly(tmp_path):
    source = tmp_path / "state.db"
    make_hermes_db(source)
    store = ArchiveStore(tmp_path / "archive.sqlite3")

    with pytest.raises(ValueError, match="Hermes session not found"):
        import_hermes_sessions(store, source_db=source, session_ids=["missing-session"])


def test_hermes_home_and_explicit_database_resolution(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "profiles" / "coder"))
    assert hermes_home() == tmp_path / "profiles" / "coder"
    assert hermes_state_db_path() == tmp_path / "profiles" / "coder" / "state.db"
    assert hermes_state_db_path(tmp_path / "custom" / "state.db") == tmp_path / "custom" / "state.db"
    assert hermes_state_db_path(tmp_path / "custom-directory") == tmp_path / "custom-directory" / "state.db"


def test_hermes_tool_outputs_are_archived_but_not_searchable_or_exposed_to_mcp_reads(tmp_path):
    source = tmp_path / "state.db"
    make_hermes_db(source)
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    import_hermes_sessions(store, source_db=source, session_ids=["session-1"])

    # Tool text remains in the local normalized archive for a future local UI/audit view,
    # but the safe retrieval surface returns only non-empty user/assistant messages.
    assert store.search("two useful local-first projects") == []
    visible = store.get_conversation("hermes", "session-1")
    assert visible is not None
    assert [item["role"] for item in visible["messages"]] == ["user", "assistant"]
    assert visible["total_messages"] == 2
    assert all("metadata" not in item for item in visible["messages"])
    assert "Found two useful local-first projects" not in json.dumps(visible, ensure_ascii=False)
