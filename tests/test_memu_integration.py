from subprocess import CompletedProcess

from aibrain.integrations.memu import run_hermes_action


def test_install_requires_explicit_confirmation():
    calls = []
    result = run_hermes_action(
        "install",
        confirm=False,
        which=lambda name: "/usr/bin/memu-hermes",
        run=lambda *args, **kwargs: calls.append((args, kwargs)) or CompletedProcess(args[0], 0),
    )
    assert result == 2
    assert calls == []


def test_install_invokes_official_cli_after_confirmation():
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return CompletedProcess(command, 0)

    result = run_hermes_action(
        "install",
        confirm=True,
        which=lambda name: "/usr/bin/memu-hermes",
        run=fake_run,
    )
    assert result == 0
    assert calls[0][0] == [
        "/usr/bin/memu-hermes",
        "install",
        "--non-interactive",
        "--language",
        "en",
    ]
    assert calls[0][1]["check"] is False
    assert calls[0][1]["env"]["MEMU_TELEMETRY"] == "0"


def test_missing_memu_returns_actionable_code():
    result = run_hermes_action("doctor", which=lambda name: None)
    assert result == 127


def test_retrieve_rejects_empty_query_without_invoking_cli():
    calls = []
    result = run_hermes_action(
        "retrieve",
        query=" ",
        which=lambda name: "/usr/bin/memu-hermes",
        run=lambda *args, **kwargs: calls.append(args) or CompletedProcess(args[0], 0),
    )
    assert result == 2
    assert calls == []
