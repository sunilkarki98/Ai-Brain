#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
PYTHON_BIN="\${AI_BRAIN_PYTHON:-python3}"
VENV_DIR="$ROOT/.venv"
APP_DIR="\${XDG_DATA_HOME:-$HOME/.local/share}/applications"

fail() {
  printf 'AI Brain setup failed: %s\n' "$*" >&2
  exit 1
}

command -v "$PYTHON_BIN" >/dev/null 2>&1 || fail "Python 3.11 or newer is required."
"$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' \
  || fail "Python 3.11 or newer is required."

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR" \
    || fail "Could not create .venv. On Ubuntu, install the python3-venv package and retry."
fi

VENV_PYTHON="$VENV_DIR/bin/python"
"$VENV_PYTHON" -m pip --version >/dev/null 2>&1 \
  || "$VENV_PYTHON" -m ensurepip --upgrade \
  || fail "pip is unavailable inside .venv."

printf '\nInstalling the local dashboard dependencies...\n'
"$VENV_PYTHON" -m pip install --upgrade pip
(
  cd "$ROOT"
  "$VENV_PYTHON" -m pip install -e ".[web]"
)

mkdir -p "$APP_DIR"

desktop_quote() {
  local value="$1"
  value="\${value//\\/\\\\}"
  value="\${value//\"/\\\"}"
  value="\${value//%/%%}"
  printf '"%s"' "$value"
}

LAUNCH_SCRIPT="$(desktop_quote "$ROOT/scripts/launch-dashboard.sh")"
STOP_SCRIPT="$(desktop_quote "$ROOT/scripts/stop-dashboard.sh")"
LAUNCH_FILE="$APP_DIR/ai-brain.desktop"
STOP_FILE="$APP_DIR/ai-brain-stop.desktop"

launch_tmp="$(mktemp "$APP_DIR/.ai-brain.XXXXXX")"
stop_tmp="$(mktemp "$APP_DIR/.ai-brain-stop.XXXXXX")"
trap 'rm -f "$launch_tmp" "$stop_tmp"' EXIT

cat > "$launch_tmp" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=AI Brain
Comment=Open your private local AI knowledge archive
Exec=/usr/bin/env bash $LAUNCH_SCRIPT
Terminal=false
Categories=Office;Utility;
StartupNotify=true
EOF

cat > "$stop_tmp" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Stop AI Brain
Comment=Stop the local AI Brain dashboard
Exec=/usr/bin/env bash $STOP_SCRIPT
Terminal=false
Categories=Office;Utility;
StartupNotify=false
EOF

chmod 644 "$launch_tmp" "$stop_tmp"
mv -f "$launch_tmp" "$LAUNCH_FILE"
mv -f "$stop_tmp" "$STOP_FILE"
trap - EXIT

if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$LAUNCH_FILE"
  desktop-file-validate "$STOP_FILE"
fi

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
fi

printf '\nAI Brain desktop shortcuts installed.\n'
printf 'Open "AI Brain" from the Applications menu. Use "Stop AI Brain" to stop it.\n'
printf 'Dashboard URL: http://127.0.0.1:8765\n'
printf 'Logs: %s/ai-brain/dashboard.log\n' "\${XDG_STATE_HOME:-$HOME/.local/state}"
printf '\nOnly the dashboard extra was installed. MemU and Hermes hooks were not installed or changed.\n'
