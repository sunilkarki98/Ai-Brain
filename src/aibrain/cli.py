"""Command-line interface for the first archive milestone."""

from __future__ import annotations

import argparse
import json
import sys

from aibrain.archive import ArchiveStore, import_chatgpt_export, import_hermes_sessions
from aibrain.integrations import run_hermes_action
from aibrain.memory.memu import (
    commit_memu_run,
    prepare_memu_run,
    preview_memory_candidates,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aibrain", description="Local-first personal AI knowledge hub")
    parser.add_argument("--db", help="Archive database path (defaults to the local AI Brain data directory)")
    commands = parser.add_subparsers(dest="command", required=True)

    import_command = commands.add_parser("import-chatgpt", help="Import a ChatGPT ZIP or conversations.json export")
    import_command.add_argument("path", help="Path to the downloaded ChatGPT export")

    hermes_command = commands.add_parser(
        "import-hermes",
        help="Read Hermes state.db in read-only mode and archive active session messages",
    )
    hermes_command.add_argument(
        "--source-db",
        help="Path to Hermes state.db (defaults to $HERMES_HOME/state.db or ~/.hermes/state.db)",
    )
    hermes_command.add_argument(
        "--session-id",
        action="append",
        help="Import only this Hermes session ID; repeat to select several",
    )

    search_command = commands.add_parser("search", help="Search archived conversations")
    search_command.add_argument("query")
    search_command.add_argument("--limit", type=int, default=20)

    commands.add_parser("stats", help="Show local archive counts")
    commands.add_parser("conversations", help="List recently imported conversations")

    dashboard = commands.add_parser("dashboard", help="Start the local AI Brain web dashboard")
    dashboard.add_argument("--port", type=int, default=8765, help="Loopback HTTP port (default: 8765)")

    memory = commands.add_parser("memory", help="Prepare and review reusable memories")
    memory_actions = memory.add_subparsers(dest="memory_action", required=True)
    prepare = memory_actions.add_parser(
        "prepare",
        help="Prepare a source-linked MemU run from archived conversations (does not run an agent)",
    )
    prepare.add_argument("--limit", type=int, default=10, help="Maximum conversations to prepare (1–10)")
    prepare.add_argument(
        "--conversation-id",
        action="append",
        dest="conversation_ids",
        help="Select an exact conversation ID; repeat to select several",
    )
    prepare.add_argument("--dry-run", action="store_true", help="Preview candidates without invoking MemU")
    commit = memory_actions.add_parser("commit", help="Commit reviewed memory files into MemU")
    commit.add_argument("run_id", help="Run ID returned by memory prepare")
    commit.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm you reviewed the generated memory files and want to persist them",
    )

    integrations = commands.add_parser("integrations", help="Manage optional AI-tool integrations")
    hosts = integrations.add_subparsers(dest="host", required=True)
    hermes = hosts.add_parser("hermes", help="Use MemU's maintained Hermes integration")
    actions = hermes.add_subparsers(dest="integration_action", required=True)

    actions.add_parser("doctor", help="Check the MemU and Hermes integration configuration")
    install = actions.add_parser("install", help="Install the MemU hook and managed Hermes instructions")
    install.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm changes to Hermes hook configuration and the managed SOUL.md section",
    )
    retrieve = actions.add_parser("retrieve", help="Search the shared MemU memory")
    retrieve.add_argument("query")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.command == "integrations":
            return run_hermes_action(
                args.integration_action,
                query=getattr(args, "query", None),
                confirm=getattr(args, "confirm", False),
            )
        if args.command == "dashboard":
            from aibrain.web import serve

            return serve(args.db, port=args.port)

        store = ArchiveStore(args.db)
        if args.command == "memory":
            if args.memory_action == "prepare":
                if args.dry_run:
                    print(json.dumps(preview_memory_candidates(
                        store,
                        limit=args.limit,
                        conversation_ids=args.conversation_ids,
                    ), indent=2, ensure_ascii=False))
                    return 0
                result = prepare_memu_run(
                    store,
                    limit=args.limit,
                    conversation_ids=args.conversation_ids,
                )
                print(json.dumps(result, indent=2, ensure_ascii=False))
                return 0
            if args.memory_action == "commit":
                if not args.confirm:
                    print(
                        "Review the generated Markdown memory files first. "
                        "Rerun with --confirm only when you are ready to commit.",
                        file=sys.stderr,
                    )
                    return 2
                result = commit_memu_run(store, args.run_id)
                print(json.dumps(result, indent=2, ensure_ascii=False))
                return 0
        if args.command == "import-chatgpt":
            result = import_chatgpt_export(store, args.path)
            print(json.dumps(result, indent=2))
        elif args.command == "import-hermes":
            result = import_hermes_sessions(
                store,
                source_db=args.source_db,
                session_ids=args.session_id,
            )
            print(json.dumps(result, indent=2))
        elif args.command == "search":
            results = store.search(args.query, args.limit)
            print(json.dumps(results, indent=2, ensure_ascii=False))
        elif args.command == "stats":
            print(json.dumps(store.stats(), indent=2))
        elif args.command == "conversations":
            print(json.dumps(store.list_conversations(), indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
