# PowerSync KM Driver — macOS Replacement

Replacement macOS driver for the PowerSync KM USB cable (OTI chip VID=0x0ea0 PID=0x2213).

The original **PowerSyncKMLink.app** is 32-bit only (i386/ppc) and does not run on macOS Catalina (10.15) or later. This project provides a working replacement for macOS Ventura (13) and newer.

## What works

| Feature | Status |
|---------|--------|
| KM keyboard/mouse sharing | ✅ Works natively via USB HID |
| Menu bar status icon (⬜/🔗) | ✅ Implemented |
| Auto-mount Virtual Link disk | ✅ Implemented |
| Launch at login | ✅ LaunchAgent included |
| File transfer Mac ↔ Windows | ❌ Not possible (chip limitation, see below) |

## Installation

1. Download `PowerSyncKM-Driver-Mac.zip`
2. Unzip and run:

```bash
bash installer/install.sh
```

The installer will:
- Check Python 3 and install PyObjC if needed
- Copy the agent to `/Library/Application Support/PowerSyncKM/`
- Install a LaunchAgent for auto-start at login
- Start the menu bar app immediately

To uninstall:
```bash
bash installer/uninstall.sh
```

## Requirements

- macOS 10.15 (Catalina) or later — tested on macOS 13 (Ventura)
- Intel Mac
- Python 3 (included with macOS)
- PyObjC (`pip3 install pyobjc-framework-Cocoa --break-system-packages`)

## KM sharing usage

KM switching is controlled by the Windows PowerSync KM software:

- **Windows → Mac**: press `Alt+S` on Windows (switches keyboard/mouse to control Mac)
- **Mac → Windows**: press `⌥ Option+S` on Mac keyboard, or move mouse to screen edge

## Why file transfer is not possible

The original driver used Apple's `SCSITaskAuthoringDevice` API (removed in macOS 10.9) to send vendor SCSI commands (`0xD9 0x2A` for send, `0xD9 0x28` for receive) to the OTI-2213 chip. These commands also require the OT vendor signature (`0x4F 0x54`) in CDB bytes 14–15.

The OTI-2213 chip only accepts these vendor commands from the Windows driver side. Testing with PyUSB confirms all `0xD8`/`0xD9` commands return status=1 (fail) from the Mac side. The FAT12 Virtual Link disk is also not shared between Mac and Windows at the block level.

## Reverse engineering notes

Probe scripts (`probe2.py` – `probe9.py`) document the full USB/SCSI reverse engineering process:

- Correct CBW format: `struct.pack('<IIIBBB16s', CBW_SIG, tag, dlen, flags, lun, cdblen, cdb)` — 31 bytes
- INQUIRY returns: `"Virtual Link    0000"` (OTI identifier)
- READ CAPACITY: max LBA=2051, block size=512 (≈1MB FAT12)
- All vendor commands require `4F 54` ("OT") in CDB[14:16]
- `sendHIDPacket` CDB: `D9 33/34/36 + 11 bytes HID data + ... + 4F 54`

## Files

```
installer/
├── install.sh              — Installer script
├── uninstall.sh            — Uninstaller
└── payload/
    ├── powersync_agent.py  — PyObjC menu bar app
    └── com.powersync.km.plist  — LaunchAgent plist
PowerSyncKM-Driver-Mac.zip  — Ready-to-distribute package
probe*.py                   — USB/SCSI reverse engineering probes
```
