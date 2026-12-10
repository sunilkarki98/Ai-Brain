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
