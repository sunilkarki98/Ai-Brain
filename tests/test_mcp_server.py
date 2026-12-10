"""End-to-end tests for the local MCP tool surface."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import AsyncGenerator

import pytest

pytest.importorskip("mcp")

from mcp.client.session import ClientSession
from mcp.shared.memory import create_connected_server_and_client_session

from aibrain.archive.chatgpt import parse_chatgpt_conversation
from aibrain.archive.store import ArchiveStore
from aibrain.mcp_server import create_server


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _seed_archive(path):
    raw = {
        "id": "mcp-conversation-1",
        "title": "Personal AI Brain architecture",
        "create_time": 1700000000,
        "update_time": 1700000100,
        "current_node": "assistant-final",
        "mapping": {
            "root": {"id": "root", "message": None, "parent": None, "children": ["user-1"]},
            "user-1": {
                "id": "user-1",
                "parent": "root",
                "children": ["assistant-final"],
                "message": {
                    "author": {"role": "user"},
                    "content": {"parts": ["I want a local-first archive with MCP access."]},
                    "create_time": 1700000001,
                },
            },
            "assistant-final": {
                "id": "assistant-final",
                "parent": "user-1",
                "children": [],
                "message": {
                    "author": {"role": "assistant"},
                    "content": {"parts": ["Use a read-only MCP interface over SQLite."]},
                    "create_time": 1700000002,
                },
            },
            "assistant-analysis": {
                "id": "assistant-analysis",
                "parent": "user-1",
                "children": [],
                "message": {
                    "author": {"role": "assistant"},
                    "content": {"parts": ["never expose private internal content"]},
                    "metadata": {"channel": "analysis"},
                    "create_time": 1700000003,
                },
            },
        },
    }
    store = ArchiveStore(path)
    store.import_conversation(parse_chatgpt_conversation(raw))
    return store


@pytest.fixture
async def client_session(tmp_path):
    archive_path = tmp_path / "archive.sqlite3"
    _seed_archive(archive_path)
    server = create_server(archive_path)
    async with create_connected_server_and_client_session(server, raise_exceptions=True) as session:
        yield session


@pytest.mark.anyio
async def test_mcp_server_exposes_only_read_tools(client_session: ClientSession):
    result = await client_session.list_tools()
    names = {tool.name for tool in result.tools}
    assert all(tool.annotations and tool.annotations.readOnlyHint is True for tool in result.tools)
    assert names == {
        "search_conversations",
        "list_recent_conversations",
        "get_conversation",
        "get_archive_stats",
    }


@pytest.mark.anyio
async def test_mcp_can_search_archive_and_filter_by_provider(client_session: ClientSession):
    result = await client_session.call_tool(
        "search_conversations",
        {"query": "local-first archive", "provider": "chatgpt", "limit": 5},
    )
    assert not result.isError
    structured = result.structuredContent
    assert structured["result_count"] >= 1
    assert all(row["provider"] == "chatgpt" for row in structured["results"])
    assert "Personal AI Brain architecture" in json.dumps(structured)


@pytest.mark.anyio
async def test_mcp_lists_recent_conversations_and_reads_paginated_messages(client_session: ClientSession):
    listed = await client_session.call_tool(
        "list_recent_conversations",
        {"provider": "chatgpt", "limit": 5},
    )
    assert listed.structuredContent["conversation_count"] == 1

    first_page = await client_session.call_tool(
        "get_conversation",
        {"provider": "chatgpt", "conversation_id": "mcp-conversation-1", "limit": 1},
    )
    first = first_page.structuredContent
    assert first["found"] is True
    assert first["total_messages"] == 2
    assert first["has_more"] is True
    assert first["messages"][0]["message_id"] == "user-1"

    second_page = await client_session.call_tool(
        "get_conversation",
        {
            "provider": "chatgpt",
            "conversation_id": "mcp-conversation-1",
            "limit": 1,
            "offset": 1,
        },
    )
    assert second_page.structuredContent["messages"][0]["message_id"] == "assistant-final"


@pytest.mark.anyio
async def test_mcp_never_exposes_raw_source_or_internal_channels(client_session: ClientSession):
    result = await client_session.call_tool(
        "get_conversation",
        {"provider": "chatgpt", "conversation_id": "mcp-conversation-1"},
    )
    serialized = json.dumps(result.structuredContent, ensure_ascii=False)
    assert "never expose private internal content" not in serialized
    assert "raw_data" not in serialized
    assert "raw_json" not in serialized


@pytest.mark.anyio
async def test_mcp_archive_stats_are_read_only(client_session: ClientSession):
    result = await client_session.call_tool("get_archive_stats", {})
    assert result.structuredContent == {
        "conversations": 1,
        "messages": 2,
        "source_versions": 1,
    }
