#!/usr/bin/env bash
# Add the panel to the app menu / dock for the current user (no sudo needed).
set -e
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ICONS="$HOME/.local/share/icons/hicolor"

for size in 16 24 32 48 64 128 256 512; do
  install -Dm644 "$APP_DIR/packaging/icons/ai-control-panel-$size.png" \
    "$ICONS/${size}x${size}/apps/ai-control-panel.png"
done

install -Dm644 /dev/stdin "$HOME/.local/share/applications/ai-control-panel.desktop" <<DESKTOP
[Desktop Entry]
Name=Local AI Control Panel
Comment=Manage local AI services, Claude Desktop and VS Code
Exec=python3 $APP_DIR/app.py
Icon=ai-control-panel
StartupWMClass=ai-control-panel
Terminal=false
Type=Application
Categories=System;Utility;
DESKTOP

gtk-update-icon-cache -q -t "$ICONS" 2>/dev/null || true
update-desktop-database -q "$HOME/.local/share/applications" 2>/dev/null || true
echo "Installed launcher: Local AI Control Panel"
