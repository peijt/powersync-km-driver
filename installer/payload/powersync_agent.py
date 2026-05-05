#!/usr/bin/env python3
"""
PowerSync KM Agent — macOS menu bar app
Monitors OTI USB cable, manages VL disk, shows connection status.
Uses only system Python + PyObjC (pre-installed on macOS).
"""
import subprocess, threading, time, os, sys, traceback
import objc
from Foundation import NSObject, NSTimer, NSRunLoop, NSDefaultRunLoopMode
from AppKit import (NSApplication, NSStatusBar, NSMenu, NSMenuItem,
                    NSImage, NSVariableStatusItemLength, NSWorkspace)
from PyObjCTools import AppHelper

VID = "0x0ea0"
PID = "0x2213"
VL_DEVICE  = "/dev/disk2"
VL_MOUNT   = "/Volumes/Untitled"
ICON_ON  = "🔗"   # connected
ICON_OFF = "⬜"   # disconnected
ICON_KM  = "⌨️"   # KM active

APP_SUPPORT = os.path.expanduser("~/Library/Application Support/PowerSyncKM")
LOG_PATH    = os.path.join(APP_SUPPORT, "agent.log")

os.makedirs(APP_SUPPORT, exist_ok=True)

def log(msg):
    ts   = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(LOG_PATH, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass

def is_device_connected() -> bool:
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPUSBDataType"], stderr=subprocess.DEVNULL, text=True)
        return "PowersyncKMLink" in out or "0ea0" in out.lower()
    except Exception:
        return False

def is_vl_mounted() -> bool:
    return os.path.isdir(VL_MOUNT)

def mount_vl():
    if not is_vl_mounted() and os.path.exists(VL_DEVICE):
        subprocess.run(["diskutil", "mount", VL_DEVICE], capture_output=True)
        time.sleep(0.5)

def unmount_vl():
    if is_vl_mounted():
        subprocess.run(["diskutil", "unmount", VL_MOUNT], capture_output=True)

def open_vl_in_finder():
    mount_vl()
    if is_vl_mounted():
        subprocess.run(["open", VL_MOUNT])
    else:
        subprocess.run(["osascript", "-e",
            'display dialog "Virtual Link disk not found. Is the cable connected?" '
            'buttons {"OK"} default button "OK"'])

def read_vl_files():
    """Return list of (name, size) for files on VL disk."""
    mount_vl()
    if not is_vl_mounted():
        return []
    result = []
    for entry in os.scandir(VL_MOUNT):
        if entry.is_file() and not entry.name.startswith('.'):
            result.append((entry.name, entry.stat().st_size))
    return result


class AppDelegate(NSObject):

    def applicationDidFinishLaunching_(self, notification):
        try:
            self._connected  = False
            self._km_active  = False

            # Status bar item
            bar   = NSStatusBar.systemStatusBar()
            self._item = bar.statusItemWithLength_(NSVariableStatusItemLength)
            self._item.setTitle_(ICON_OFF)

            # Build menu
            self._menu = NSMenu.alloc().init()

            self._status_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "PowerSync KM — 未连接", None, "")
            self._status_item.setEnabled_(False)
            self._menu.addItem_(self._status_item)

            self._menu.addItem_(NSMenuItem.separatorItem())

            open_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "打开 Virtual Link 磁盘", "openVL:", "o")
            open_item.setTarget_(self)
            self._menu.addItem_(open_item)

            files_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "查看磁盘文件…", "showFiles:", "")
            files_item.setTarget_(self)
            self._menu.addItem_(files_item)

            self._menu.addItem_(NSMenuItem.separatorItem())

            log_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "查看日志", "openLog:", "")
            log_item.setTarget_(self)
            self._menu.addItem_(log_item)

            quit_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "退出", "quitApp:", "q")
            quit_item.setTarget_(self)
            self._menu.addItem_(quit_item)

            self._item.setMenu_(self._menu)

            # Poll timer every 3 seconds
            self._timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                3.0, self, "pollStatus:", None, True)

            log("PowerSync KM Agent started")
        except Exception:
            log("CRASH in applicationDidFinishLaunching_:\n" + traceback.format_exc())
            raise

    @objc.IBAction
    def pollStatus_(self, sender):
        try:
            connected = is_device_connected()
            if connected != self._connected:
                self._connected = connected
                if connected:
                    log("Cable connected")
                    mount_vl()
                    self._notify("PowerSync KM 已连接", "USB 数据线已接入，Virtual Link 磁盘已挂载。")
                else:
                    log("Cable disconnected")
                    self._notify("PowerSync KM 已断开", "USB 数据线已拔出。")

            if connected:
                self._item.setTitle_(ICON_ON)
                self._status_item.setTitle_("PowerSync KM — 已连接 ✓")
            else:
                self._item.setTitle_(ICON_OFF)
                self._status_item.setTitle_("PowerSync KM — 未连接")
        except Exception:
            log("ERROR in pollStatus_:\n" + traceback.format_exc())

    @objc.IBAction
    def openVL_(self, sender):
        open_vl_in_finder()

    @objc.IBAction
    def showFiles_(self, sender):
        files = read_vl_files()
        if not files:
            msg = "Virtual Link 磁盘为空或未挂载。"
        else:
            lines = "\n".join(f"• {n}  ({s} bytes)" for n, s in files)
            msg   = f"Virtual Link 文件 ({len(files)} 个):\n\n{lines}"
        subprocess.run(["osascript", "-e",
            f'display dialog {repr(msg)} buttons {{"确定"}} default button "确定"'])

    @objc.IBAction
    def openLog_(self, sender):
        subprocess.run(["open", LOG_PATH])

    @objc.IBAction
    def quitApp_(self, sender):
        log("Agent stopped by user")
        NSApplication.sharedApplication().terminate_(None)

    @objc.python_method
    def _notify(self, title, body):
        try:
            subprocess.run(["osascript", "-e",
                f'display notification "{body}" with title "{title}"'],
                capture_output=True)
        except Exception:
            pass


def main():
    app  = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)   # NSApplicationActivationPolicyAccessory (no Dock icon)
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
