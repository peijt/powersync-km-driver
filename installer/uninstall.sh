#!/bin/bash
# PowerSync KM Driver Uninstaller

INSTALL_DIR="/Library/Application Support/PowerSyncKM"
PLIST_DST="$HOME/Library/LaunchAgents/com.powersync.km.plist"

echo ">>> 卸载 PowerSync KM Driver..."
launchctl bootout "gui/$(id -u)" "$PLIST_DST" 2>/dev/null || true
rm -f "$PLIST_DST"
sudo rm -rf "$INSTALL_DIR"
echo ">>> 卸载完成。"
