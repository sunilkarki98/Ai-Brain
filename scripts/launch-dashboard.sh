#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
VENV_PYTHON="$ROOT/.venv/bin/python"
APP_BIN="$ROOT/.venv/bin/aibrain"
PORT="\${AI_BRAIN_PORT:-8765}"
URL="http://127.0.0.1:$PORT"
STATE_DIR="\${XDG_STATE_HOME:-$HOME/.local/state}/ai-brain"
LOG_FILE="$STATE_DIR/dashboard.log"
PID_FILE="$STATE_DIR/dashboard.pid"

notify_user() {
  if command -v notify-send >/dev/null 2>&1; then
    notify-send --app-name="AI Brain" "$1" "$2" >/dev/null 2>&1 || true
  fi
}

dashboard_ready() {
  "$VENV_PYTHON" -c '
import sys
import urllib.request

try:
    with urllib.request.urlopen(sys.argv[1], timeout=1) as response:
        page = response.read(8192).decode("utf-8", errors="replace")
    raise SystemExit(0 if "AI Brain" in page and "csrf-token" in page else 1)
except Exception:
    raise SystemExit(1)
' "$URL" >/dev/null 2>&1
}

if [[ ! "$PORT" =~ ^[0-9]{1,5}$ ]] || (( PORT < 1024 || PORT > 65535 )); then
  notify_user "AI Brain could not start" "Invalid local port: $PORT"
  exit 1
fi

if [[ ! -x "$VENV_PYTHON" || ! -x "$APP_BIN" ]]; then
  notify_user "AI Brain needs setup" "Run bash scripts/install-desktop.sh from the AI Brain folder first."
  exit 1
fi

umask 077
mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR"
touch "$LOG_FILE"
chmod 600 "$LOG_FILE"

if dashboard_ready; then
  (command -v xdg-open >/dev/null 2>&1 && xdg-open "$URL" >/dev/null 2>&1) &
  exit 0
fi

printf '\n[%s] Starting AI Brain dashboard on %s\n' "$(date --iso-8601=seconds)" "$URL" >> "$LOG_FILE"

nohup "$APP_BIN" dashboard --port "$PORT" >> "$LOG_FILE" 2>&1 </dev/null &
server_pid=$!
printf '%s\n' "$server_pid" > "$PID_FILE"
chmod 600 "$PID_FILE"

for _ in {1..20}; do
  if dashboard_ready; then
    (command -v xdg-open >/dev/null 2>&1 && xdg-open "$URL" >/dev/null 2>&1) &
    exit 0
  fi
  if ! kill -0 "$server_pid" 2>/dev/null; then
    break
  fi
  sleep 1
done

rm -f "$PID_FILE"
notify_user "AI Brain did not start" "Check the log file: $LOG_FILE"
exit 1
