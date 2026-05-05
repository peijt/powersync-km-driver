#!/usr/bin/env python3
"""Fine-grained SCSI probe — run with sudo"""
import struct, time, sys

try:
    import usb.core, usb.util
except ImportError:
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.11/site-packages")
    import usb.core, usb.util

VID, PID  = 0x0ea0, 0x2213
EP_OUT    = 0x02
EP_IN     = 0x81
INTF      = 0
CBW_SIG   = 0x43425355
CSW_SIG   = 0x53425355

def make_cbw(tag, data_len, flags, lun, cdb):
    cdb16 = cdb[:16].ljust(16, b'\x00')
    return struct.pack('<IIIBBBB16s',
                       CBW_SIG, tag, data_len, flags,
                       lun & 0xf, len(cdb) & 0x1f, 0, cdb16)

def clear_stall(dev):
    """Clear endpoint stalls after a PIPE error."""
    try:
        dev.clear_halt(EP_IN)
    except Exception:
        pass
    try:
        dev.clear_halt(EP_OUT)
    except Exception:
        pass

def bot_cmd(dev, tag, cdb, data_len, flags, lun=0, timeout=3000):
    cbw = make_cbw(tag, data_len, flags, lun, cdb)
    try:
        dev.write(EP_OUT, cbw, timeout=timeout)
        data = b""
        if flags == 0x80 and data_len > 0:
            data = bytes(dev.read(EP_IN, data_len, timeout=timeout))
        csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
        sig, rtag, residue, status = struct.unpack('<IIIB', csw[:13])
        return data, status, residue
    except usb.core.USBError as e:
        clear_stall(dev)
        return None, -1, str(e)

dev = usb.core.find(idVendor=VID, idProduct=PID)
if not dev:
    print("Device not found"); sys.exit(1)

if dev.is_kernel_driver_active(INTF):
    dev.detach_kernel_driver(INTF)
dev.set_configuration()
usb.util.claim_interface(dev, INTF)
print("Device claimed.\n")

tag = 1

# ── Try 0xD8 with various data lengths ───────────────────────────────────────
print("=== CMD 0xD8 (poll) — trying different buffer sizes ===")
for size in [4, 8, 16, 40, 64, 128, 256, 512, 552, 1024]:
    cdb  = bytes([0xD8, 0, 0, 0, (size>>8)&0xff, size&0xff, 0, 0])
    data, status, extra = bot_cmd(dev, tag, cdb, size, 0x80, lun=0)
    tag += 1
    if data is not None:
        nonzero = [i for i,b in enumerate(data) if b != 0]
        print(f"  size={size:4d}: status={status} residue={extra} "
              f"got={len(data)}B nonzero_at={nonzero[:8]}")
        if nonzero:
            print(f"           hex: {data.hex()[:80]}")
        break
    else:
        print(f"  size={size:4d}: ERROR {extra}")
    time.sleep(0.1)

# ── Try 0xD8 with LUN encoded differently ────────────────────────────────────
print("\n=== CMD 0xD8 — different CDB byte patterns ===")
for b1 in [0x00, 0x01, 0x80]:
    cdb  = bytes([0xD8, b1, 0, 0, 0x02, 0x28, 0, 0])  # 552 bytes
    data, status, extra = bot_cmd(dev, tag, cdb, 552, 0x80, lun=0)
    tag += 1
    if data is not None:
        print(f"  CDB[1]={b1:#04x}: status={status} got={len(data)}B hex={data[:16].hex()}")
    else:
        print(f"  CDB[1]={b1:#04x}: ERROR {extra}")
    time.sleep(0.1)

# ── Try 0xD9 send ─────────────────────────────────────────────────────────────
print("\n=== CMD 0xD9 (transfer) — send test packet ===")
payload = bytes([0x01]*552)  # dummy 552-byte packet
for size in [552, 512, 64]:
    cdb  = bytes([0xD9, 0, 0, 0, (size>>8)&0xff, size&0xff, 0, 0])
    cbw  = make_cbw(tag, size, 0x00, 0, cdb)
    try:
        dev.write(EP_OUT, cbw, timeout=3000)
        dev.write(EP_OUT, payload[:size], timeout=3000)
        csw  = bytes(dev.read(EP_IN, 13, timeout=3000))
        sig, rtag, residue, status = struct.unpack('<IIIB', csw[:13])
        print(f"  OUT size={size}: status={status} residue={residue}")
    except usb.core.USBError as e:
        clear_stall(dev)
        print(f"  OUT size={size}: ERROR {e}")
    tag += 1
    time.sleep(0.1)

# ── Try standard INQUIRY to confirm device responds to SCSI ──────────────────
print("\n=== Standard SCSI INQUIRY (sanity check) ===")
cdb  = bytes([0x12, 0, 0, 0, 36, 0])   # INQUIRY, 36 bytes
data, status, extra = bot_cmd(dev, tag, cdb, 36, 0x80, lun=0)
tag += 1
if data:
    print(f"  INQUIRY ok: {data.hex()}")
else:
    print(f"  INQUIRY failed: {extra}")

usb.util.release_interface(dev, INTF)
dev.attach_kernel_driver(INTF)
print("\nDone. Kernel driver restored.")
