#!/usr/bin/env python3
"""Probe6: check CBW format, try control transfers and init sequence"""
import struct, time, sys

try:
    import usb.core, usb.util
except ImportError:
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.11/site-packages")
    import usb.core, usb.util

VID, PID  = 0x0ea0, 0x2213
EP_OUT, EP_IN, INTF = 0x02, 0x81, 0
CBW_SIG = 0x43425355

dev = usb.core.find(idVendor=VID, idProduct=PID)
if not dev: print("Not found"); sys.exit(1)
if dev.is_kernel_driver_active(INTF):
    dev.detach_kernel_driver(INTF)
dev.set_configuration()
usb.util.claim_interface(dev, INTF)
print("Device open.\n")

def clr():
    for ep in [EP_IN, EP_OUT]:
        try: dev.clear_halt(ep)
        except: pass

# ── 1. Correct 31-byte CBW (fix: was 32 bytes before) ────────────────────────
def cbw31(tag, dlen, flags, lun, cdb):
    """Correct 31-byte CBW per USB BOT spec."""
    c = cdb[:16].ljust(16, b'\x00')
    return struct.pack('<IIIBBB16s',   # 4+4+4+1+1+1+16 = 31 bytes
                       CBW_SIG, tag, dlen, flags, lun & 0xf, len(cdb) & 0x1f, c)

print(f"CBW size check: {len(cbw31(1,0,0,0,b'\\x00'))} bytes (must be 31)")

# ── 2. Try INQUIRY with 31-byte CBW ──────────────────────────────────────────
print("\n=== INQUIRY with correct 31-byte CBW ===")
try:
    cdb = bytes([0x12, 0, 0, 0, 36, 0])
    dev.write(EP_OUT, cbw31(1, 36, 0x80, 0, cdb), timeout=3000)
    print("  CBW sent OK")
    data = bytes(dev.read(EP_IN, 36, timeout=3000))
    print(f"  Data: {data.hex()}")
    csw = bytes(dev.read(EP_IN, 13, timeout=3000))
    _, _, res, st = struct.unpack('<IIIB', csw)
    print(f"  CSW: status={st} residue={res}")
except usb.core.USBTimeoutError as e:
    clr(); print(f"  TIMEOUT: {e}")
except usb.core.USBError as e:
    clr(); print(f"  ERROR: {e}")

time.sleep(0.3)

# ── 3. Try vendor control transfers (device init) ────────────────────────────
print("\n=== Vendor control transfers ===")
for bmReq, bReq, wVal, wIdx in [
    (0x40, 0xFF, 0x0000, 0x0000),   # vendor reset
    (0x40, 0xE1, 0x8080, 0x0280),   # OTi-7301 receiver mode
    (0x40, 0xE2, 0x8080, 0x0280),   # OTi-7301 sender mode
    (0xC0, 0xFF, 0x0000, 0x0000),   # vendor query
    (0x40, 0x01, 0x0000, 0x0000),   # generic vendor cmd
]:
    try:
        ret = dev.ctrl_transfer(bmReq, bReq, wVal, wIdx, b'\x00'*8, timeout=1000)
        print(f"  bmReq={bmReq:#04x} bReq={bReq:#04x} wVal={wVal:#06x}: OK ret={ret}")
    except usb.core.USBTimeoutError:
        print(f"  bmReq={bmReq:#04x} bReq={bReq:#04x} wVal={wVal:#06x}: TIMEOUT")
    except usb.core.USBError as e:
        print(f"  bmReq={bmReq:#04x} bReq={bReq:#04x} wVal={wVal:#06x}: {e}")
    time.sleep(0.1)

# ── 4. After control transfer, retry INQUIRY ─────────────────────────────────
print("\n=== INQUIRY after control transfers ===")
try:
    cdb = bytes([0x12, 0, 0, 0, 36, 0])
    dev.write(EP_OUT, cbw31(2, 36, 0x80, 0, cdb), timeout=3000)
    data = bytes(dev.read(EP_IN, 36, timeout=3000))
    csw  = bytes(dev.read(EP_IN, 13, timeout=3000))
    _, _, res, st = struct.unpack('<IIIB', csw)
    print(f"  status={st} data={data.hex()}")
except Exception as e:
    clr(); print(f"  {e}")

# ── 5. Try 0xD8 with correct CBW ─────────────────────────────────────────────
print("\n=== 0xD8 with correct 31-byte CBW ===")
for size in [8, 12, 16, 512]:
    try:
        cdb = bytes([0xD8, 0, 0, 0, (size>>8)&0xff, size&0xff, 0, 0])
        dev.write(EP_OUT, cbw31(3, size, 0x80, 0, cdb), timeout=1000)
        data = bytes(dev.read(EP_IN, size, timeout=1000))
        csw  = bytes(dev.read(EP_IN, 13, timeout=1000))
        _, _, res, st = struct.unpack('<IIIB', csw)
        print(f"  size={size}: status={st} data={data[:16].hex()}")
        break
    except usb.core.USBTimeoutError:
        clr(); print(f"  size={size}: TIMEOUT")
    except usb.core.USBError as e:
        clr(); print(f"  size={size}: {e}")
    time.sleep(0.2)

usb.util.release_interface(dev, INTF)
dev.attach_kernel_driver(INTF)
print("\nDone.")
