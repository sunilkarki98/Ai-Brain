from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from aibrain.archive.chatgpt import parse_chatgpt_conversation
from aibrain.archive.store import ArchiveStore
from aibrain.web import create_app


def sample_chatgpt_export():
    return [
        {
            "id": "dashboard-chat-1",
            "title": "Personal AI Brain architecture",
            "create_time": 1700000000,
            "update_time": 1700000100,
            "current_node": "assistant-1",
            "mapping": {
                "root": {"id": "root", "message": None, "parent": None, "children": ["user-1"]},
                "user-1": {
                    "id": "user-1",
                    "parent": "root",
                    "children": ["assistant-1"],
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": ["I want a local-first personal AI archive."]},
                        "create_time": 1700000001,
                    },
                },
                "assistant-1": {
                    "id": "assistant-1",
                    "parent": "user-1",
                    "children": [],
                    "message": {
                        "author": {"role": "assistant"},
                        "content": {"parts": ["Use SQLite and a read-only local dashboard."]},
                        "create_time": 1700000002,
                    },
                },
            },
        }
    ]


def client_for(tmp_path):
    app = create_app(tmp_path / "data" / "archive.sqlite3")
    client = TestClient(app, base_url="http://127.0.0.1")
    home = client.get("/")
    assert home.status_code == 200
    assert "httponly" in home.headers.get("set-cookie", "").lower()
    token = client.cookies.get("csrf_token")
    assert token
    return client, token


def test_dashboard_serves_local_page_and_static_assets(tmp_path):
    client, _ = client_for(tmp_path)

    page = client.get("/")
    hostile_host = client.get("/", headers={"Host": "remote.example"})
    css = client.get("/static/app.css")
    js = client.get("/static/app.js")

    assert "AI Brain" in page.text
    assert hostile_host.status_code == 400
    assert css.status_code == 200
    assert "grid-template-columns" in css.text
    assert js.status_code == 200
    assert "search_conversations" not in js.text
    assert "Content-Security-Policy" in page.headers
    assert page.headers["Cache-Control"] == "no-store"


def test_dashboard_chatgpt_upload_updates_archive_and_source_status(tmp_path):
    client, token = client_for(tmp_path)
    payload = json.dumps(sample_chatgpt_export(), ensure_ascii=False).encode()

    response = client.post(
        "/api/import/chatgpt",
        files={"file": ("conversations.json", payload, "application/json")},
        headers={"X-CSRF-Token": token},
    )

    assert response.status_code == 200
    assert response.json()["total_conversations"] == 1
    assert response.json()["inserted_or_updated"] == 1
    overview = client.get("/api/overview").json()
    assert overview["stats"]["conversations"] == 1
    assert overview["providers"][0]["provider"] == "chatgpt"
    assert overview["providers"][0]["searchable_messages"] == 2

    search = client.get("/api/conversations", params={"q": "local-first archive"}).json()
    assert search["count"] == 1
    assert search["results"][0]["provider"] == "chatgpt"

    detail = client.get("/api/conversations/chatgpt/dashboard-chat-1").json()
    assert detail["messages"][0]["content"] == "I want a local-first personal AI archive."
    assert "raw_data" not in json.dumps(detail)


def test_dashboard_rejects_mutations_without_csrf_or_from_foreign_origin(tmp_path):
    client, token = client_for(tmp_path)

    missing = client.post("/api/import/hermes", json={})
    foreign = client.post(
        "/api/import/hermes",
        json={},
        headers={
            "X-CSRF-Token": token,
            "Origin": "https://attacker.example",
        },
    )

    assert missing.status_code == 403
    assert foreign.status_code == 403


def test_dashboard_hermes_import_endpoint_reports_local_import(monkeypatch, tmp_path):
    client, token = client_for(tmp_path)

    import aibrain.web as web

    monkeypatch.setattr(
        web,
        "import_hermes_sessions",
        lambda store: {
            "total_sessions": 2,
            "inserted_or_updated": 1,
            "unchanged": 1,
            "active_messages_seen": 7,
        },
    )
    response = client.post("/api/import/hermes", json={}, headers={"X-CSRF-Token": token})

    assert response.status_code == 200
    assert response.json()["total_conversations"] == 2
    assert response.json()["inserted_or_updated"] == 1
    assert response.json()["active_messages_seen"] == 7


def make_memory_review_run(tmp_path: Path, archive_path: Path):
    run_id = "run-dashboard_test"
    workspace = tmp_path / ".memu" / "developer" / "runs" / run_id
    (workspace / "memory").mkdir(parents=True)
    (workspace / "skill").mkdir(parents=True)
    (workspace / "memory" / "working-preferences.md").write_text(
        "# Working preferences\n\nKeep my work private.\n",
        encoding="utf-8",
    )
    (workspace / "skill" / "discarded-skill.md").write_text(
        "# Unwanted skill\n\nThis should be rejected.\n",
        encoding="utf-8",
    )

    sidecar = archive_path.parent / "memu-runs" / run_id
    sidecar.mkdir(parents=True)
    manifest = {
        "schema_version": 1,
        "run_id": run_id,
        "status": "prepared",
        "created_at": "2026-12-10T00:00:00+00:00",
        "memu_workspace": str(workspace),
        "source_conversations": [
            {
                "provider": "chatgpt",
                "conversation_id": "dashboard-chat-1",
                "archive_id": "archive-id",
                "title": "Personal AI Brain architecture",
                "message_count": 2,
                "messages": [
                    {
                        "item_index": 0,
                        "message_id": "user-1",
                        "role": "user",
                        "source_ref": "chatgpt:dashboard-chat-1#user-1",
                    }
                ],
            }
        ],
    }
    (sidecar / "sources.json").write_text(json.dumps(manifest), encoding="utf-8")
    return run_id, workspace, sidecar / "sources.json"


def test_dashboard_reviews_edits_approves_rejects_and_commits_only_approved_files(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("HOME", str(tmp_path))
    archive_path = tmp_path / "data" / "archive.sqlite3"
    run_id, workspace, manifest_path = make_memory_review_run(tmp_path, archive_path)
    client, token = client_for(tmp_path)

    listed = client.get("/api/memory/runs").json()["runs"]
    assert listed[0]["run_id"] == run_id
    assert listed[0]["pending_count"] == 2

    files = client.get(f"/api/memory/runs/{run_id}/files").json()["files"]
    assert len(files) == 2
    assert files[0]["source_conversations"][0]["provider"] == "chatgpt"

    edited = client.put(
        f"/api/memory/runs/{run_id}/files/memory/working-preferences.md",
        json={"content": "# Updated preferences\n\nKeep all archives local.\n"},
        headers={"X-CSRF-Token": token},
    )
    assert edited.status_code == 200
    assert edited.json()["decision"] == "pending"

    approved = client.post(
        f"/api/memory/runs/{run_id}/decision",
        json={"track": "memory", "name": "working-preferences.md", "decision": "approved"},
        headers={"X-CSRF-Token": token},
    )
    rejected = client.post(
        f"/api/memory/runs/{run_id}/decision",
        json={"track": "skill", "name": "discarded-skill.md", "decision": "rejected"},
        headers={"X-CSRF-Token": token},
    )
    assert approved.status_code == 200
    assert rejected.status_code == 200

    import aibrain.memory.memu as memu

    def fake_commit(store, selected_run_id, **kwargs):
        assert selected_run_id == run_id
        assert (workspace / "memory" / "working-preferences.md").is_file()
        assert not (workspace / "skill" / "discarded-skill.md").exists()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["status"] = "committed"
        manifest["committed_files"] = [{"track": "memory", "name": "working-preferences"}]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return {"status": "committed", "run_id": run_id, "committed_files": manifest["committed_files"]}

    monkeypatch.setattr(memu, "_memu_executable", lambda which: "/usr/bin/memu")
    monkeypatch.setattr(memu, "_doctor", lambda **kwargs: None)
    monkeypatch.setattr(memu, "commit_memu_run", fake_commit)
    committed = client.post(
        f"/api/memory/runs/{run_id}/commit",
        json={},
        headers={"X-CSRF-Token": token},
    )

    assert committed.status_code == 200
    assert committed.json()["review_summary"]["approved"] == ["memory/working-preferences.md"]
    assert committed.json()["review_summary"]["rejected"] == ["skill/discarded-skill.md"]
    rejected_copy = manifest_path.parent / "rejected" / "skill" / "discarded-skill.md"
    assert rejected_copy.read_text(encoding="utf-8").startswith("# Unwanted skill")
    final_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert final_manifest["status"] == "committed"
    assert final_manifest["review_summary"]["approved"] == ["memory/working-preferences.md"]


def test_dashboard_blocks_commit_until_every_file_has_a_decision(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    archive_path = tmp_path / "data" / "archive.sqlite3"
    run_id, _, _ = make_memory_review_run(tmp_path, archive_path)
    client, token = client_for(tmp_path)

    response = client.post(
        f"/api/memory/runs/{run_id}/commit",
        json={},
        headers={"X-CSRF-Token": token},
    )

    assert response.status_code == 400
    assert "Review every generated file" in response.json()["detail"]

def test_dashboard_prepares_memory_batch_without_executing_or_committing(monkeypatch, tmp_path):
    client, token = client_for(tmp_path)

    import aibrain.web as web

    calls = []

    def fake_prepare(store, *, limit):
        calls.append(limit)
        return {
            "status": "prepared_not_executed",
            "run_id": "run-dashboard_prepare",
            "conversation_count": 3,
            "executor_prompt": "Review the staged jobs and create draft memory files.",
            "note": "No agent was launched and no memory was committed.",
        }

    monkeypatch.setattr(web, "prepare_memu_run", fake_prepare)
    response = client.post(
        "/api/memory/prepare?limit=99",
        json={},
        headers={"X-CSRF-Token": token},
    )

    assert response.status_code == 200
    assert calls == [10]
    assert response.json()["status"] == "prepared_not_executed"
    assert response.json()["run_id"] == "run-dashboard_prepare"
    assert response.json()["conversation_count"] == 3
    assert "executor_prompt" in response.json()
    assert "no memory was committed" in response.json()["note"]

