#!/usr/bin/env bash
# Add the panel to the app menu / dock for the current user (no sudo needed).
# Re-run this after moving the repo folder.
set -e
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$HOME/.local/bin/ai-control-panel"
# Named after the app's ID (APP_ID in ui/common.py) so GNOME matches the
# window to this launcher and shows its icon in the dock.
APP_ID="io.github.mcmrobin.AIControlPanel"
DESKTOP_FILE="$HOME/.local/share/applications/$APP_ID.desktop"
# Launcher name used before the GTK 4 version.
rm -f "$HOME/.local/share/applications/ai-control-panel.desktop"

# A small wrapper with a fixed path. The launcher always runs this, so moving
# the repo only changes the wrapper, never the .desktop entry (which GNOME
# Shell caches and may not re-read until the next login).
install -Dm755 /dev/stdin "$BIN" <<WRAPPER
#!/bin/sh
exec python3 "$APP_DIR/app.py" "\$@"
WRAPPER

NEW_ENTRY="[Desktop Entry]
Name=Local AI Control Panel
Comment=Run local AI models and set up a development laptop
Exec=$BIN
Icon=utilities-system-monitor
StartupWMClass=$APP_ID
Terminal=false
Type=Application
Categories=System;Utility;"

if [ "$(cat "$DESKTOP_FILE" 2>/dev/null)" != "$NEW_ENTRY" ]; then
  # Remove then recreate (rather than overwrite) so GNOME notices the change.
  rm -f "$DESKTOP_FILE"
  sleep 1
  mkdir -p "$(dirname "$DESKTOP_FILE")"
  printf '%s\n' "$NEW_ENTRY" > "$DESKTOP_FILE"
fi

update-desktop-database -q "$HOME/.local/share/applications" 2>/dev/null || true
echo "Installed launcher: Local AI Control Panel -> $APP_DIR"
