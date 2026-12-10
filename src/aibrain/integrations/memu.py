"""Thin, safety-gated wrapper around MemU's maintained Hermes adapter."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence


Which = Callable[[str], str | None]
Run = Callable[..., subprocess.CompletedProcess[str]]


def run_hermes_action(
    action: str,
    *,
    query: str | None = None,
    confirm: bool = False,
    which: Which = shutil.which,
    run: Run = subprocess.run,
) -> int:
    """Invoke MemU without shell interpolation or silent local configuration writes."""
    executable = which("memu-hermes")
    if not executable:
        print('MemU is not installed. Install it with: python -m pip install -e ".[memory]"')
        return 127

    if action == "install":
        if not confirm:
            print("This installs the MemU hook and edits the managed section of Hermes SOUL.md.")
            print("It also adds a managed on-session-end hook to Hermes configuration.")
            print("Review the MemU integration first, then rerun with --confirm.")
            return 2
        arguments: Sequence[str] = ("install", "--non-interactive", "--language", "en")
    elif action == "doctor":
        arguments = ("doctor",)
    elif action == "retrieve":
        if not query or not query.strip():
            print("A non-empty query is required.")
            return 2
        arguments = ("retrieve", query)
    else:
        print(f"Unsupported Hermes integration action: {action}")
        return 2

    environment = __import__("os").environ.copy()
    environment.setdefault("MEMU_TELEMETRY", "0")
    completed = run(
        [executable, *arguments],
        check=False,
        text=True,
        env=environment,
    )
    return int(completed.returncode)
