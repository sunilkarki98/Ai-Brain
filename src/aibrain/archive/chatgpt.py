"""Importer for ChatGPT data exports (conversations.json or the ZIP export).

The original conversation object is retained in the archive's source_versions
table. Normalized messages are an additional searchable representation.
"""

from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aibrain.archive.models import ArchivedConversation, ArchivedMessage
from aibrain.archive.store import ArchiveStore


# These channels are model-internal or control-flow artifacts. The untouched
# export remains preserved in source_versions, but they are not indexed or
# exposed to agent retrieval.
EXCLUDED_CHANNELS = frozenset({"analysis", "justify", "confidence", "delegate_summary", "juicepred"})


def _iso_timestamp(value: Any) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=UTC).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _parts_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = content
    elif isinstance(content, dict):
        parts = content.get("parts")
        if not isinstance(parts, list):
            text_value = content.get("text") or content.get("transcript")
            return text_value.strip() if isinstance(text_value, str) else ""
    else:
        return ""

    extracted: list[str] = []
    for part in parts:
        if isinstance(part, str):
            if part.strip():
                extracted.append(part.strip())
            continue
        if not isinstance(part, dict):
            continue
        text_value = part.get("text") or part.get("transcript") or part.get("alt_text")
        if isinstance(text_value, str) and text_value.strip():
            extracted.append(text_value.strip())
            continue
        content_type = str(part.get("content_type") or part.get("type") or "").lower()
        if "image" in content_type:
            extracted.append("[image attachment]")
        elif "audio" in content_type:
            extracted.append("[audio attachment]")
        elif "video" in content_type:
            extracted.append("[video attachment]")
        elif "file" in content_type:
            extracted.append("[file attachment]")
    return "\n".join(extracted)


def parse_chatgpt_conversation(raw: dict[str, Any]) -> ArchivedConversation:
    conversation_id = raw.get("id")
    if not isinstance(conversation_id, str) or not conversation_id.strip():
        raise ValueError("ChatGPT conversation is missing a valid id")

    mapping = raw.get("mapping")
    if not isinstance(mapping, dict):
        raise ValueError(f"Conversation {conversation_id} has no valid message mapping")

    nodes: list[tuple[float | None, int, str, dict[str, Any], dict[str, Any]]] = []
    for index, (node_id, node) in enumerate(mapping.items()):
        if not isinstance(node, dict):
            continue
        message = node.get("message")
        if not isinstance(message, dict):
            continue
        timestamp_value = message.get("create_time")
        sort_time = float(timestamp_value) if isinstance(timestamp_value, (int, float)) and not isinstance(timestamp_value, bool) else None
        nodes.append((sort_time, index, str(node_id), node, message))

    if all(item[0] is not None for item in nodes):
        nodes.sort(key=lambda item: (item[0], item[1]))
    messages: list[ArchivedMessage] = []
    for _, _, node_id, node, message in nodes:
        author = message.get("author") if isinstance(message.get("author"), dict) else {}
        role = author.get("role")
        if role not in {"user", "assistant"}:
            continue
        raw_metadata = message.get("metadata") if isinstance(message.get("metadata"), dict) else {}
        channel = raw_metadata.get("channel")
        if isinstance(channel, str) and channel.lower() in EXCLUDED_CHANNELS:
            continue
        recipient = message.get("recipient")
        if role == "assistant" and recipient not in (None, "", "all"):
            continue
        content = _parts_to_text(message.get("content"))
        metadata = {
            "node_id": node_id,
            "parent": node.get("parent"),
            "children": node.get("children", []),
            "author": author,
            "recipient": message.get("recipient"),
            "channel": channel,
        }
        messages.append(
            ArchivedMessage(
                external_id=node_id,
                sequence=len(messages),
                role=role,
                content=content,
                created_at=_iso_timestamp(message.get("create_time")),
                metadata=metadata,
            )
        )

    title = raw.get("title")
    if not isinstance(title, str) or not title.strip():
        title = "Untitled conversation"

    metadata = {
        "current_node": raw.get("current_node"),
        "moderation_results": raw.get("moderation_results"),
        "is_archived": raw.get("is_archived"),
        "is_starred": raw.get("is_starred"),
    }
    return ArchivedConversation(
        provider="chatgpt",
        external_id=conversation_id,
        title=title.strip(),
        created_at=_iso_timestamp(raw.get("create_time")),
        updated_at=_iso_timestamp(raw.get("update_time")),
        metadata=metadata,
        raw_data=raw,
        messages=tuple(messages),
    )


def load_chatgpt_export(path: str | Path) -> list[ArchivedConversation]:
    """Read and validate all conversations before the caller writes any data."""
    export_path = Path(path).expanduser()
    if not export_path.is_file():
        raise FileNotFoundError(f"Export file not found: {export_path}")

    if zipfile.is_zipfile(export_path):
        with zipfile.ZipFile(export_path) as archive:
            candidates = [
                name
                for name in archive.namelist()
                if name.lower() == "conversations.json" or name.lower().endswith("/conversations.json")
            ]
            if len(candidates) != 1:
                raise ValueError("ZIP export must contain exactly one conversations.json file")
            raw_json = archive.read(candidates[0]).decode("utf-8-sig")
    else:
        raw_json = export_path.read_text(encoding="utf-8-sig")

    payload = json.loads(raw_json)
    if isinstance(payload, dict) and isinstance(payload.get("conversations"), list):
        rows = payload["conversations"]
    elif isinstance(payload, list):
        rows = payload
    else:
        raise ValueError("Expected a ChatGPT export array or an object containing conversations")

    parsed: list[ArchivedConversation] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Conversation at index {index} is not an object")
        try:
            parsed.append(parse_chatgpt_conversation(row))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid conversation at index {index}: {exc}") from exc
    return parsed


def import_chatgpt_export(store: ArchiveStore, path: str | Path) -> dict[str, int]:
    """Import a ChatGPT export idempotently, preserving each raw source version."""
    conversations = load_chatgpt_export(path)
    inserted_or_updated = 0
    unchanged = 0
    source_name = Path(path).name
    for conversation in conversations:
        changed = store.import_conversation(conversation, source_name=source_name)
        if changed:
            inserted_or_updated += 1
        else:
            unchanged += 1
    return {
        "total": len(conversations),
        "inserted_or_updated": inserted_or_updated,
        "unchanged": unchanged,
    }
