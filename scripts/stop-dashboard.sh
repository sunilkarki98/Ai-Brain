#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
APP_BIN="$ROOT/.venv/bin/aibrain"
STATE_DIR="\${XDG_STATE_HOME:-$HOME/.local/state}/ai-brain"
PID_FILE="$STATE_DIR/dashboard.pid"

notify_user() {
  if command -v notify-send >/dev/null 2>&1; then
    notify-send --app-name="AI Brain" "$1" "$2" >/dev/null 2>&1 || true
  fi
}

if [[ ! -f "$PID_FILE" ]]; then
  notify_user "AI Brain" "No dashboard process launched by the desktop shortcut was found."
  exit 0
fi

read -r server_pid < "$PID_FILE"
if [[ ! "$server_pid" =~ ^[0-9]+$ ]]; then
  rm -f "$PID_FILE"
  notify_user "AI Brain" "Removed an invalid dashboard process record."
  exit 1
fi

if ! kill -0 "$server_pid" 2>/dev/null; then
  rm -f "$PID_FILE"
  notify_user "AI Brain" "The dashboard was already stopped."
  exit 0
fi

process_args="$(ps -p "$server_pid" -o args= 2>/dev/null || true)"
if [[ "$process_args" != *"$APP_BIN dashboard"* ]]; then
  rm -f "$PID_FILE"
  notify_user "AI Brain" "The recorded process no longer matches the AI Brain dashboard; it was not stopped."
  exit 1
fi

kill -TERM "$server_pid"
for _ in {1..10}; do
  if ! kill -0 "$server_pid" 2>/dev/null; then
    rm -f "$PID_FILE"
    notify_user "AI Brain" "The local dashboard has stopped."
    exit 0
  fi
  sleep 1
done

notify_user "AI Brain is still stopping" "The stop signal was sent. Check the dashboard log if it does not exit."
exit 1
