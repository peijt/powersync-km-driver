#!/bin/bash
# PowerSync KM Driver Installer
# Compatible: macOS 10.15 (Catalina) and later, Intel Mac

set -e

INSTALL_DIR="/Library/Application Support/PowerSyncKM"
PLIST_SRC="$(dirname "$0")/payload/com.powersync.km.plist"
AGENT_SRC="$(dirname "$0")/payload/powersync_agent.py"
PLIST_DST="$HOME/Library/LaunchAgents/com.powersync.km.plist"

echo "======================================"
echo "  PowerSync KM Driver — 安装程序"
echo "======================================"
echo ""

# Check macOS version
MACOS=$(sw_vers -productVersion | cut -d. -f1)
if [ "$MACOS" -lt 10 ]; then
    echo "错误：需要 macOS 10.15 或更高版本"
    exit 1
fi

# Check Python3 and install PyObjC if needed
echo ">>> 检查 Python 依赖..."
if ! python3 -c "import AppKit" 2>/dev/null; then
    echo "    安装 PyObjC（菜单栏界面依赖）..."
    python3 -m pip install pyobjc-framework-Cocoa --break-system-packages -q
fi
if ! python3 -c "import AppKit" 2>/dev/null; then
    echo "错误：PyObjC 安装失败，请手动运行："
    echo "  pip3 install pyobjc-framework-Cocoa --break-system-packages"
    exit 1
fi
echo "    PyObjC OK"

echo ">>> 创建目录..."
sudo mkdir -p "$INSTALL_DIR"
mkdir -p "$HOME/Library/LaunchAgents"

echo ">>> 安装 Agent..."
sudo cp "$AGENT_SRC" "$INSTALL_DIR/powersync_agent.py"
sudo chmod 755 "$INSTALL_DIR/powersync_agent.py"

echo ">>> 安装 LaunchAgent..."
# Update plist with correct python path
sed "s|/usr/bin/python3|$(which python3)|g" "$PLIST_SRC" > "$PLIST_DST"
chmod 644 "$PLIST_DST"

echo ">>> 加载 LaunchAgent..."
launchctl bootout "gui/$(id -u)" "$PLIST_DST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST_DST"

echo ""
echo "======================================"
echo "  安装完成！"
echo ""
echo "  菜单栏右上角会出现 ⬜ 图标"
echo "  接上 USB 线后图标变为 🔗"
echo "  KM 键鼠共享自动工作，无需设置"
echo "  点击图标 → 打开 Virtual Link 磁盘"
echo "======================================"
