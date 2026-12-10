"""Provider-neutral conversation models used by archive adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ArchivedMessage:
    external_id: str
    sequence: int
    role: str
    content: str
    created_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ArchivedConversation:
    provider: str
    external_id: str
    title: str
    created_at: str | None
    updated_at: str | None
    metadata: dict[str, Any]
    raw_data: dict[str, Any]
    messages: tuple[ArchivedMessage, ...]
