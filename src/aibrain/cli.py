"""Command-line interface for the first archive milestone."""

from __future__ import annotations

import argparse
import json
import sys

from aibrain.archive import ArchiveStore, import_chatgpt_export


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aibrain", description="Local-first personal AI knowledge hub")
    parser.add_argument("--db", help="Archive database path (defaults to the local AI Brain data directory)")
    commands = parser.add_subparsers(dest="command", required=True)

    import_command = commands.add_parser("import-chatgpt", help="Import a ChatGPT ZIP or conversations.json export")
    import_command.add_argument("path", help="Path to the downloaded ChatGPT export")

    search_command = commands.add_parser("search", help="Search archived conversations")
    search_command.add_argument("query")
    search_command.add_argument("--limit", type=int, default=20)

    commands.add_parser("stats", help="Show local archive counts")
    commands.add_parser("conversations", help="List recently imported conversations")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    store = ArchiveStore(args.db)
    try:
        if args.command == "import-chatgpt":
            result = import_chatgpt_export(store, args.path)
            print(json.dumps(result, indent=2))
        elif args.command == "search":
            results = store.search(args.query, args.limit)
            print(json.dumps(results, indent=2, ensure_ascii=False))
        elif args.command == "stats":
            print(json.dumps(store.stats(), indent=2))
        elif args.command == "conversations":
            print(json.dumps(store.list_conversations(), indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
