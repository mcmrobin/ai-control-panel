#!/usr/bin/env bash
# Add the panel to the app menu / dock for the current user (no sudo needed).
set -e
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

install -Dm644 /dev/stdin "$HOME/.local/share/applications/ai-control-panel.desktop" <<DESKTOP
[Desktop Entry]
Name=Local AI Control Panel
Comment=Manage local AI services, Claude Desktop and VS Code
Exec=python3 $APP_DIR/app.py
Icon=utilities-system-monitor
StartupWMClass=ai-control-panel
Terminal=false
Type=Application
Categories=System;Utility;
DESKTOP

update-desktop-database -q "$HOME/.local/share/applications" 2>/dev/null || true
echo "Installed launcher: Local AI Control Panel"
