#!/usr/bin/env bash
# Install agy-statusline: copy files and wire into agy settings.json.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${AGY_STATUSLINE_HOME:-$HOME/.config/agy-statusline}"
SETTINGS="$HOME/.gemini/antigravity-cli/settings.json"
PY="${PYTHON:-python3}"

command -v "$PY" >/dev/null 2>&1 || { echo "python3 not found"; exit 1; }

echo "Installing required dependencies..."
"$PY" -m pip install -q psutil --upgrade --break-system-packages || echo "Warning: failed to install psutil, CPU/MEM indicators will not work"

echo "Installing agy-statusline to $DEST"
mkdir -p "$DEST"
cp -R "$SRC/agy_statusline.py" "$SRC/config.json" "$DEST/"
[ -f "$SRC/sample_payload.json" ] && cp "$SRC/sample_payload.json" "$DEST/" || true

# Merge statusLine into settings.json (backup first).
mkdir -p "$(dirname "$SETTINGS")"
if [ -f "$SETTINGS" ]; then
  cp "$SETTINGS" "$SETTINGS.bak"
  echo "Backed up existing settings to $SETTINGS.bak"
fi

"$PY" - "$SETTINGS" "$DEST/agy_statusline.py" <<'PYEOF'
import json, sys, os
settings_path, cmd = sys.argv[1], sys.argv[2]
data = {}
if os.path.isfile(settings_path):
    try:
        with open(settings_path) as f:
            data = json.load(f)
    except Exception:
        data = {}
data["statusLine"] = {"command": cmd, "enabled": True}
with open(settings_path, "w") as f:
    json.dump(data, f, indent=2)
    f.write("\n")
print("Updated", settings_path)
PYEOF

echo
echo "Done. Restart agy (or run: /statusline on) to see it."
echo "Edit $DEST/config.json to toggle indicators."
