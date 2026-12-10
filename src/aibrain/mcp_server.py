"""Read-only MCP server for querying an existing local AI Brain archive."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from aibrain.archive.store import ArchiveStore, default_database_path

INSTRUCTIONS = """AI Brain is a local, read-only archive of conversations imported from supported AI tools.

Use search_conversations to find relevant prior discussions. Use get_conversation to inspect
the supporting messages and source IDs before treating a result as evidence. list_recent_conversations
helps discover what has been archived; get_archive_stats reports coverage.

The archive may contain user messages and assistant replies. Assistant suggestions are not
automatically user preferences or decisions. Distinguish what the user said, what an assistant
suggested, and what the user later accepted. Cite provider, conversation ID, and message ID
when referring to prior context.

This server is read-only. It cannot import, modify, delete, approve, or write memories.
It never exposes original raw export payloads, provider system prompts, model reasoning sidecars,
or local credentials. Memory extraction and review remain in the AI Brain CLI workflow.
"""


def _reader(path: str | Path | None) -> ArchiveStore:
    """Open the configured archive without creating, migrating, or modifying it."""
    return ArchiveStore(path or default_database_path(), read_only=True)


def create_server(database_path: str | Path | None = None):
    """Build the stdio MCP server; the MCP dependency is optional."""
    try:
        from mcp.server.fastmcp import FastMCP
        from mcp.types import ToolAnnotations
    except ImportError as exc:
        raise RuntimeError(
            'MCP support is optional. Install it with: python -m pip install -e ".[mcp]"'
        ) from exc

    path = Path(database_path).expanduser() if database_path is not None else default_database_path()
    server = FastMCP("AI Brain", instructions=INSTRUCTIONS)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def search_conversations(
        query: str,
        provider: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search indexed conversation text with exact keyword matching.

        Args:
            query: Words or phrase to search for.
            provider: Optional provider filter such as chatgpt or hermes.
            limit: Maximum results to return (1–50).
        """
        bounded_limit = max(1, min(int(limit), 50))
        store = _reader(path)
        results = store.search(query, bounded_limit, provider=provider)
        return {
            "query": query,
            "provider": provider,
            "result_count": len(results),
            "results": results,
        }

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def list_recent_conversations(
        provider: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """List recently imported conversations without loading their message bodies.

        Args:
            provider: Optional provider filter such as chatgpt or hermes.
            limit: Maximum conversations to list (1–100).
        """
        bounded_limit = max(1, min(int(limit), 100))
        store = _reader(path)
        conversations = store.list_conversations(bounded_limit, provider=provider)
        return {
            "provider": provider,
            "conversation_count": len(conversations),
            "conversations": conversations,
        }

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def get_conversation(
        provider: str,
        conversation_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Read normalized messages for one archived conversation.

        Args:
            provider: Source provider, for example chatgpt or hermes.
            conversation_id: The source provider's conversation/session ID.
            limit: Maximum messages to return (1–200).
            offset: Number of messages to skip for pagination.
        """
        bounded_limit = max(1, min(int(limit), 200))
        bounded_offset = max(0, int(offset))
        store = _reader(path)
        conversation = store.get_conversation(
            provider,
            conversation_id,
            limit=bounded_limit,
            offset=bounded_offset,
        )
        if conversation is None:
            return {
                "found": False,
                "provider": provider,
                "conversation_id": conversation_id,
            }
        return {"found": True, **conversation}

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def get_archive_stats() -> dict[str, int]:
        """Get the number of conversations, normalized messages, and archived source versions."""
        store = _reader(path)
        return store.stats()

    return server


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="aibrain-mcp",
        description="Start the read-only AI Brain MCP server over stdio",
    )
    parser.add_argument(
        "--db",
        help="Path to an existing AI Brain archive database (defaults to the local XDG data directory)",
    )
    args = parser.parse_args()
    server = create_server(args.db)
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
