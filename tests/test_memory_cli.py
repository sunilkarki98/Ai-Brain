from aibrain.cli import build_parser


def test_memory_prepare_cli_supports_preview_and_exact_conversation_ids():
    args = build_parser().parse_args(
        ["memory", "prepare", "--dry-run", "--limit", "2", "--conversation-id", "chat-1"]
    )
    assert args.command == "memory"
    assert args.memory_action == "prepare"
    assert args.dry_run is True
    assert args.limit == 2
    assert args.conversation_ids == ["chat-1"]


def test_memory_commit_cli_requires_explicit_confirmation_flag():
    args = build_parser().parse_args(["memory", "commit", "run-test", "--confirm"])
    assert args.command == "memory"
    assert args.memory_action == "commit"
    assert args.run_id == "run-test"
    assert args.confirm is True
