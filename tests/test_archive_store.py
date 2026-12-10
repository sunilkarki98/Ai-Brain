from aibrain.archive.chatgpt import parse_chatgpt_conversation
from aibrain.archive.store import ArchiveStore


def conversation(text):
    return parse_chatgpt_conversation(
        {
            "id": "search-test",
            "title": "Python project setup",
            "mapping": {
                "one": {
                    "parent": None,
                    "children": [],
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": [text]},
                        "create_time": 1700000000,
                    },
                }
            },
        }
    )


def test_search_returns_source_conversation(tmp_path):
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(conversation("I prefer Python and SQLite for local tools"))

    results = store.search("SQLite local")
    assert len(results) == 1
    assert results[0]["provider"] == "chatgpt"
    assert results[0]["title"] == "Python project setup"


def test_updated_conversation_refreshes_search_index(tmp_path):
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(conversation("Use SQLite for a local archive"))
    store.import_conversation(conversation("Use PostgreSQL for a hosted backend"))

    assert store.search("SQLite") == []
    assert len(store.search("PostgreSQL")) == 1



def test_memory_candidates_follow_current_node_ancestry(tmp_path):
    from aibrain.archive.chatgpt import parse_chatgpt_conversation

    raw = {
        "id": "branched-chat",
        "title": "Branch selection",
        "current_node": "current-answer",
        "mapping": {
            "user": {
                "id": "user",
                "parent": None,
                "children": ["old-answer", "current-answer"],
                "message": {
                    "author": {"role": "user"},
                    "content": {"parts": ["Keep my history local."]},
                    "create_time": 1700000001,
                },
            },
            "old-answer": {
                "id": "old-answer",
                "parent": "user",
                "children": [],
                "message": {
                    "author": {"role": "assistant"},
                    "content": {"parts": ["Put the history in a public cloud bucket."]},
                    "create_time": 1700000002,
                },
            },
            "current-answer": {
                "id": "current-answer",
                "parent": "user",
                "children": [],
                "message": {
                    "author": {"role": "assistant"},
                    "content": {"parts": ["Keep it in local SQLite."]},
                    "create_time": 1700000003,
                },
            },
        },
    }
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(parse_chatgpt_conversation(raw))

    candidates = store.list_memory_candidates()
    assert candidates[0]["branch_mode"] == "current_node_ancestry"
    assert [item["external_id"] for item in candidates[0]["messages"]] == [
        "user",
        "current-answer",
    ]


def test_read_only_archive_reader_can_query_but_cannot_write(tmp_path):
    import pytest

    path = tmp_path / "archive.sqlite3"
    store = ArchiveStore(path)
    store.import_conversation(conversation("A local searchable archive with source history"))

    reader = ArchiveStore(path, read_only=True)
    assert reader.search("searchable archive")
    assert reader.stats() == {"conversations": 1, "messages": 1, "source_versions": 1}
    assert reader.list_conversations()[0]["external_id"] == "search-test"

    with pytest.raises(PermissionError, match="read-only"):
        reader.import_conversation(conversation("A write must be rejected"))


def test_read_only_archive_reader_never_creates_a_missing_database(tmp_path):
    import pytest

    missing = tmp_path / "does-not-exist.sqlite3"
    with pytest.raises(FileNotFoundError, match="not found"):
        ArchiveStore(missing, read_only=True)
    assert not missing.exists()


def test_get_conversation_returns_normalized_messages_without_raw_source_payload(tmp_path):
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(conversation("A safe normalized conversation body"))

    result = store.get_conversation("chatgpt", "search-test", limit=1)
    assert result is not None
    assert result["total_messages"] == 1
    assert result["messages"][0]["content"] == "A safe normalized conversation body"
    assert "raw_data" not in result
    assert "raw_json" not in result
