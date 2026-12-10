import json
import zipfile

import pytest

from aibrain.archive.chatgpt import load_chatgpt_export
from aibrain.archive.store import ArchiveStore


def sample_conversation(content="Hello from ChatGPT"):
    return {
        "id": "conversation-1",
        "title": "A test conversation",
        "create_time": 1700000000,
        "update_time": 1700000100,
        "current_node": "assistant-node",
        "mapping": {
            "root": {"id": "root", "message": None, "parent": None, "children": ["user-node"]},
            "user-node": {
                "id": "user-node",
                "parent": "root",
                "children": ["assistant-node"],
                "message": {
                    "author": {"role": "user"},
                    "content": {"content_type": "text", "parts": ["What is my project?"]},
                    "create_time": 1700000001,
                },
            },
            "assistant-node": {
                "id": "assistant-node",
                "parent": "user-node",
                "children": [],
                "message": {
                    "author": {"role": "assistant"},
                    "content": {"content_type": "text", "parts": [content]},
                    "create_time": 1700000002,
                },
            },
        },
    }


def test_load_chatgpt_json_export(tmp_path):
    path = tmp_path / "conversations.json"
    path.write_text(json.dumps([sample_conversation()]), encoding="utf-8")
    conversations = load_chatgpt_export(path)
    assert len(conversations) == 1
    assert conversations[0].external_id == "conversation-1"
    assert [message.role for message in conversations[0].messages] == ["user", "assistant"]
    assert conversations[0].messages[1].content == "Hello from ChatGPT"


def test_load_chatgpt_zip_export(tmp_path):
    path = tmp_path / "chatgpt-export.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("account/conversations.json", json.dumps([sample_conversation()]))
    conversations = load_chatgpt_export(path)
    assert len(conversations) == 1


def test_rejects_invalid_conversation_before_import(tmp_path):
    path = tmp_path / "conversations.json"
    path.write_text(json.dumps([sample_conversation(), {"title": "missing id"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="index 1"):
        load_chatgpt_export(path)


def test_source_payload_is_preserved_and_reimport_is_idempotent(tmp_path):
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    path = tmp_path / "conversations.json"
    path.write_text(json.dumps([sample_conversation()]), encoding="utf-8")

    from aibrain.archive.chatgpt import import_chatgpt_export

    first = import_chatgpt_export(store, path)
    second = import_chatgpt_export(store, path)

    assert first == {"total": 1, "inserted_or_updated": 1, "unchanged": 0}
    assert second == {"total": 1, "inserted_or_updated": 0, "unchanged": 1}
    assert store.stats() == {"conversations": 1, "messages": 2, "source_versions": 1}


def test_changed_export_keeps_previous_raw_source_version(tmp_path):
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    first = load_chatgpt_export_from_object(sample_conversation())
    second = load_chatgpt_export_from_object(sample_conversation("Updated answer"))

    assert store.import_conversation(first)
    assert store.import_conversation(second)
    assert store.stats()["source_versions"] == 2
    assert store.stats()["messages"] == 2


def load_chatgpt_export_from_object(raw):
    from aibrain.archive.chatgpt import parse_chatgpt_conversation

    return parse_chatgpt_conversation(raw)



def test_internal_channels_and_tool_recipient_messages_are_not_search_indexed():
    from aibrain.archive.chatgpt import parse_chatgpt_conversation

    raw = sample_conversation()
    raw["mapping"]["analysis-node"] = {
        "id": "analysis-node",
        "parent": "user-node",
        "children": [],
        "message": {
            "author": {"role": "assistant"},
            "content": {"parts": ["hidden internal reasoning"]},
            "metadata": {"channel": "analysis"},
            "create_time": 1700000003,
        },
    }
    raw["mapping"]["tool-node"] = {
        "id": "tool-node",
        "parent": "user-node",
        "children": [],
        "message": {
            "author": {"role": "assistant"},
            "recipient": "python",
            "content": {"parts": ["print('private tool input')"]},
            "create_time": 1700000004,
        },
    }

    parsed = parse_chatgpt_conversation(raw)
    indexed_text = json.dumps(
        [{"role": message.role, "content": message.content} for message in parsed.messages],
        ensure_ascii=False,
    )

    assert "hidden internal reasoning" not in indexed_text
    assert "private tool input" not in indexed_text
    assert "hidden internal reasoning" in json.dumps(parsed.raw_data, ensure_ascii=False)
    assert "private tool input" in json.dumps(parsed.raw_data, ensure_ascii=False)


def test_internal_chatgpt_channels_are_not_searchable_after_import(tmp_path):
    from aibrain.archive.chatgpt import parse_chatgpt_conversation

    raw = sample_conversation("Normal final answer")
    raw["mapping"]["analysis-node"] = {
        "id": "analysis-node",
        "parent": "user-node",
        "children": [],
        "message": {
            "author": {"role": "assistant"},
            "content": {"parts": ["hidden internal reasoning"]},
            "metadata": {"channel": "analysis"},
            "create_time": 1700000003,
        },
    }
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(parse_chatgpt_conversation(raw))

    assert store.search("reasoning") == []
    assert store.search("Normal final") 
