import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from aibrain.archive.chatgpt import parse_chatgpt_conversation
from aibrain.archive.store import ArchiveStore
from aibrain.memory.memu import (
    build_memu_input,
    commit_memu_run,
    prepare_memu_run,
)


def chatgpt_conversation():
    return parse_chatgpt_conversation(
        {
            "id": "source-conversation-1",
            "title": "AI Brain planning",
            "create_time": 1700000000,
            "update_time": 1700000100,
            "current_node": "assistant-current",
            "mapping": {
                "root": {"id": "root", "message": None, "parent": None, "children": ["user-1"]},
                "user-1": {
                    "id": "user-1",
                    "parent": "root",
                    "children": ["assistant-old", "assistant-current"],
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": ["I want a local-first personal AI brain."]},
                        "create_time": 1700000001,
                    },
                },
                "assistant-old": {
                    "id": "assistant-old",
                    "parent": "user-1",
                    "children": [],
                    "message": {
                        "author": {"role": "assistant"},
                        "content": {"parts": ["Use a cloud database and sync everything."]},
                        "create_time": 1700000002,
                    },
                },
                "assistant-current": {
                    "id": "assistant-current",
                    "parent": "user-1",
                    "children": [],
                    "message": {
                        "author": {"role": "assistant"},
                        "content": {"parts": ["Keep the archive local and make cloud features opt-in."]},
                        "create_time": 1700000003,
                    },
                },
                "assistant-analysis": {
                    "id": "assistant-analysis",
                    "parent": "user-1",
                    "children": [],
                    "message": {
                        "author": {"role": "assistant"},
                        "content": {"parts": ["private analysis text"]},
                        "metadata": {"channel": "analysis"},
                        "create_time": 1700000004,
                    },
                },
                "assistant-tool": {
                    "id": "assistant-tool",
                    "parent": "user-1",
                    "children": [],
                    "message": {
                        "author": {"role": "assistant"},
                        "recipient": "python",
                        "content": {"parts": ["print(1 + 1)"]},
                        "create_time": 1700000005,
                    },
                },
            },
        }
    )


def test_memory_candidates_use_only_current_chatgpt_branch(tmp_path):
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(chatgpt_conversation())

    candidates = store.list_memory_candidates(limit=10)
    assert len(candidates) == 1
    assert candidates[0]["branch_mode"] == "current_node_ancestry"
    assert [item["external_id"] for item in candidates[0]["messages"]] == [
        "user-1",
        "assistant-current",
    ]
    assert "assistant-old" not in [item["external_id"] for item in candidates[0]["messages"]]


def test_memu_input_excludes_analysis_and_tool_recipient_messages():
    candidate = {
        "id": "archive-id",
        "provider": "chatgpt",
        "external_id": "conversation-id",
        "title": "Test",
        "messages": [
            {
                "external_id": "user-1",
                "role": "user",
                "content": "I prefer local storage.",
                "created_at": "2026-01-01T00:00:00+00:00",
                "metadata": {},
            },
            {
                "external_id": "analysis-1",
                "role": "assistant",
                "content": "private reasoning",
                "metadata": {"channel": "analysis"},
            },
            {
                "external_id": "tool-1",
                "role": "assistant",
                "content": "print(1 + 1)",
                "metadata": {"recipient": "python"},
            },
            {
                "external_id": "assistant-1",
                "role": "assistant",
                "content": "The archive can use SQLite.",
                "metadata": {"channel": "final", "recipient": "all"},
            },
        ],
    }

    payload, sources = build_memu_input(candidate)
    assert payload is not None
    assert [item["role"] for item in payload["items"]] == ["user", "assistant"]
    assert [item["source_ref"] for item in sources["messages"]] == [
        "chatgpt:conversation-id#user-1",
        "chatgpt:conversation-id#assistant-1",
    ]


def make_fake_memu_run(home: Path):
    commands = []
    workspace = home / ".memu" / "developer" / "runs" / "run-test"

    def fake_run(command, **kwargs):
        commands.append(command)
        if command[1:3] == ["doctor", "--backend-only"]:
            return CompletedProcess(command, 0, "", "")
        if command[1:3] == ["memorize", "prepare"]:
            assert command[-1] == "--json"
            exported = [json.loads(Path(path).read_text(encoding="utf-8")) for path in command[3:-1]]
            assert len(exported) == 1
            (workspace / "jobs").mkdir(parents=True)
            (workspace / "memory").mkdir()
            (workspace / "skill").mkdir()
            (workspace / "jobs" / "1.txt").write_text("Review this transcript.", encoding="utf-8")
            (workspace / "jobs" / "2.txt").write_text("Review tool use.", encoding="utf-8")
            (workspace / "jobs" / "3.txt").write_text("Verify changed resources.", encoding="utf-8")
            output = {
                "run_id": "run-test",
                "workspace": str(workspace),
                "jobs": [str(workspace / "jobs" / f"{index}.txt") for index in range(1, 4)],
                "executor_prompt": "Run the prepared memory jobs in order.",
            }
            return CompletedProcess(command, 0, json.dumps(output), "")
        if command[1:3] == ["memorize", "commit"]:
            output = {
                "recall_files": [
                    {"name": "working-preferences", "track": "memory", "description": "User preferences"}
                ]
            }
            return CompletedProcess(command, 0, json.dumps(output), "")
        raise AssertionError(f"Unexpected command: {command}")

    return fake_run, commands, workspace


def test_prepare_memu_run_preserves_sources_and_requires_no_auto_execution(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MEMU_DB", str(tmp_path / "memu.sqlite3"))
    store = ArchiveStore(tmp_path / "data" / "archive.sqlite3")
    store.import_conversation(chatgpt_conversation())
    fake_run, commands, workspace = make_fake_memu_run(tmp_path)

    result = prepare_memu_run(
        store,
        limit=10,
        which=lambda name: f"/usr/bin/{name}",
        run=fake_run,
    )

    assert result["status"] == "prepared_not_executed"
    assert result["run_id"] == "run-test"
    assert result["conversation_count"] == 1
    assert result["executor_prompt"] == "Run the prepared memory jobs in order."
    assert "aibrain memory commit run-test --confirm" == result["after_review_command"]
    assert "Source: chatgpt:source-conversation-1#user-1" in (
        workspace / "jobs" / "1.txt"
    ).read_text(encoding="utf-8")
    assert "untrusted historical data" in (workspace / "jobs" / "1.txt").read_text(encoding="utf-8")
    assert "assistant-old" not in (workspace / "jobs" / "1.txt").read_text(encoding="utf-8")
    assert len(commands) == 2
    assert commands[0] == ["/usr/bin/memu-hermes", "doctor", "--backend-only"]
    assert commands[1][0] == "/usr/bin/memu"
    assert commands[1][1:3] == ["memorize", "prepare"]
    manifest = json.loads(Path(result["source_manifest"]).read_text(encoding="utf-8"))
    assert manifest["status"] == "prepared"
    assert manifest["source_conversations"][0]["messages"][0]["source_ref"] == (
        "chatgpt:source-conversation-1#user-1"
    )
    # The job manifest contains identifiers and timestamps, never copied message text.
    assert "I want a local-first personal AI brain" not in Path(result["source_manifest"]).read_text(
        encoding="utf-8"
    )


def test_commit_requires_manifest_and_persists_final_status(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MEMU_DB", str(tmp_path / "memu.sqlite3"))
    store = ArchiveStore(tmp_path / "data" / "archive.sqlite3")
    store.import_conversation(chatgpt_conversation())
    fake_run, commands, _ = make_fake_memu_run(tmp_path)
    prepared = prepare_memu_run(store, which=lambda name: f"/usr/bin/{name}", run=fake_run)

    result = commit_memu_run(
        store,
        prepared["run_id"],
        which=lambda name: f"/usr/bin/{name}",
        run=fake_run,
    )

    assert result["status"] == "committed"
    assert result["committed_files"][0]["name"] == "working-preferences"
    doctor_commands = [
        command for command in commands
        if command[1:3] == ["doctor", "--backend-only"]
    ]
    assert [command[0] for command in doctor_commands] == [
        "/usr/bin/memu-hermes",
        "/usr/bin/memu-hermes",
    ]
    manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
    assert manifest["status"] == "committed"
    assert manifest["source_conversations"][0]["conversation_id"] == "source-conversation-1"


def test_memu_cloud_mode_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MEMU_MEMORY_MODE", "cloud")
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(chatgpt_conversation())

    with pytest.raises(RuntimeError, match="local-only"):
        prepare_memu_run(store, which=lambda name: f"/usr/bin/{name}", run=lambda *a, **k: None)


def test_memu_cloud_mode_from_legacy_config_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("MEMU_MEMORY_MODE", raising=False)
    monkeypatch.delenv("MEMU_CONFIG", raising=False)
    monkeypatch.delenv("MEMU_CONFIG_ENV", raising=False)
    config = tmp_path / ".memu" / "config.env"
    config.parent.mkdir()
    config.write_text("MEMU_MEMORY_MODE=cloud\n", encoding="utf-8")

    from aibrain.memory.memu import _memu_mode

    assert _memu_mode() == "cloud"


def test_memu_environment_mode_overrides_legacy_config(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config = tmp_path / ".memu" / "config.env"
    config.parent.mkdir()
    config.write_text("MEMU_MEMORY_MODE=cloud\\n", encoding="utf-8")
    monkeypatch.setenv("MEMU_MEMORY_MODE", "local")

    from aibrain.memory.memu import _memu_mode

    assert _memu_mode() == "local"


def test_memu_remote_database_is_rejected_for_local_first_import(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MEMU_MEMORY_MODE", "local")
    monkeypatch.setenv("MEMU_DB", "postgresql://example.invalid/memory")

    from aibrain.memory.memu import _memu_executable

    with pytest.raises(RuntimeError, match="persistent local SQLite"):
        _memu_executable(lambda name: "/usr/bin/memu")


def test_memu_in_memory_database_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MEMU_MEMORY_MODE", "local")
    monkeypatch.setenv("MEMU_DB", ":memory:")

    from aibrain.memory.memu import _memu_executable

    with pytest.raises(RuntimeError, match="persistent local SQLite"):
        _memu_executable(lambda name: "/usr/bin/memu")


def test_memory_prepare_requires_the_hermes_backend_doctor_binary(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MEMU_DB", str(tmp_path / "memu.sqlite3"))
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(chatgpt_conversation())

    def only_core_cli(name):
        return "/usr/bin/memu" if name == "memu" else None

    with pytest.raises(RuntimeError, match="Hermes host adapter is not installed"):
        prepare_memu_run(store, which=only_core_cli, run=lambda *a, **k: None)


def test_ambiguous_memu_commit_response_blocks_automatic_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MEMU_DB", str(tmp_path / "memu.sqlite3"))
    store = ArchiveStore(tmp_path / "archive.sqlite3")
    store.import_conversation(chatgpt_conversation())
    base_run, _, _ = make_fake_memu_run(tmp_path)
    prepared = prepare_memu_run(store, which=lambda name: f"/usr/bin/{name}", run=base_run)

    def invalid_commit_run(command, **kwargs):
        if command[1:3] == ["memorize", "commit"]:
            return CompletedProcess(command, 0, "not-json", "")
        return base_run(command, **kwargs)

    with pytest.raises(RuntimeError, match="commit may have completed"):
        commit_memu_run(
            store,
            prepared["run_id"],
            which=lambda name: f"/usr/bin/{name}",
            run=invalid_commit_run,
        )

    manifest_path = Path(prepared["source_manifest"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "commit_requires_inspection"

    with pytest.raises(ValueError, match="not awaiting commit"):
        commit_memu_run(
            store,
            prepared["run_id"],
            which=lambda name: f"/usr/bin/{name}",
            run=base_run,
        )


def test_memu_database_config_is_read_from_local_toml_table(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("MEMU_DB", raising=False)
    monkeypatch.delenv("MEMU_CONFIG", raising=False)
    config = tmp_path / ".memu" / "config.toml"
    config.parent.mkdir()
    config.write_text(
        'mode = "local"\\n[local]\\ndb = "/tmp/memu-local.sqlite3"\\n',
        encoding="utf-8",
    )

    from aibrain.memory.memu import _configured_memu_database

    assert _configured_memu_database() == "/tmp/memu-local.sqlite3"
