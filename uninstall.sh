#!/usr/bin/env bash
# Uninstall agy-statusline: remove files and clear statusLine from settings.json.
set -euo pipefail

DEST="${AGY_STATUSLINE_HOME:-$HOME/.config/agy-statusline}"
SETTINGS="$HOME/.gemini/antigravity-cli/settings.json"
PY="${PYTHON:-python3}"

echo "Removing $DEST"
rm -rf "$DEST"

if [ -f "$SETTINGS" ]; then
  "$PY" - "$SETTINGS" <<'PYEOF'
import json, sys, os
p = sys.argv[1]
if os.path.isfile(p):
    try:
        d = json.load(open(p))
    except Exception:
        d = {}
    if "statusLine" in d:
        d.pop("statusLine", None)
        json.dump(d, open(p, "w"), indent=2)
        open(p, "a").write("\n")
        print("Removed statusLine from", p)
    else:
        print("No statusLine key in", p)
PYEOF
fi
echo "Uninstalled. Restart agy."
