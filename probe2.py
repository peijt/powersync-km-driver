#!/usr/bin/env python3
"""Precision SCSI probe — run with sudo after unmounting disks"""
import struct, time, sys

try:
    import usb.core, usb.util
except ImportError:
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.11/site-packages")
    import usb.core, usb.util

VID, PID = 0x0ea0, 0x2213
EP_OUT, EP_IN, INTF = 0x02, 0x81, 0

CBW_SIG = 0x43425355
CSW_SIG = 0x53425355

def open_dev():
    dev = usb.core.find(idVendor=VID, idProduct=PID)
    if not dev:
        raise RuntimeError("Device not found")
    if dev.is_kernel_driver_active(INTF):
        dev.detach_kernel_driver(INTF)
    dev.set_configuration()
    usb.util.claim_interface(dev, INTF)
    return dev

def close_dev(dev):
    try: usb.util.release_interface(dev, INTF)
    except: pass
    try: dev.attach_kernel_driver(INTF)
    except: pass

def clear(dev):
    for ep in [EP_IN, EP_OUT]:
        try: dev.clear_halt(ep)
        except: pass

def cbw(tag, dlen, flags, lun, cdb):
    cdb16 = cdb[:16].ljust(16, b'\x00')
    return struct.pack('<IIIBBBB16s',
                       CBW_SIG, tag, dlen, flags,
                       lun & 0xf, len(cdb) & 0x1f, 0, cdb16)

def do_cmd(dev, tag, cdb, dlen, flags, lun=0, out_data=None, timeout=2000):
    dev.write(EP_OUT, cbw(tag, dlen, flags, lun, cdb), timeout=timeout)
    data = b""
    if flags == 0x80 and dlen > 0:
        data = bytes(dev.read(EP_IN, dlen, timeout=timeout))
    elif flags == 0x00 and out_data:
        dev.write(EP_OUT, out_data, timeout=timeout)
    csw_raw = bytes(dev.read(EP_IN, 13, timeout=timeout))
    sig, rtag, residue, status = struct.unpack('<IIIB', csw_raw)
    return data, status, residue

tag = 1

# ── Test 1: INQUIRY on LUN 0 (sanity) ────────────────────────────────────────
print("=== 1. SCSI INQUIRY LUN 0 ===")
dev = open_dev()
try:
    data, st, res = do_cmd(dev, tag, bytes([0x12,0,0,0,36,0]), 36, 0x80)
    tag += 1
    print(f"  status={st} data={data.hex()}")
except Exception as e:
    print(f"  ERROR: {e}"); clear(dev)
close_dev(dev)

time.sleep(0.5)

# ── Test 2: 0xD8 with data_len=0 (status-only, no data phase) ────────────────
print("\n=== 2. CMD 0xD8 — no data phase (status only) ===")
dev = open_dev()
try:
    cdb  = bytes([0xD8, 0, 0, 0, 0, 0, 0, 0])
    dev.write(EP_OUT, cbw(tag, 0, 0x00, 0, cdb), timeout=2000)
    tag += 1
    csw_raw = bytes(dev.read(EP_IN, 13, timeout=2000))
    sig, rtag, residue, status = struct.unpack('<IIIB', csw_raw)
    print(f"  CSW status={status} residue={residue}  sig=0x{sig:08x}")
except Exception as e:
    print(f"  ERROR: {e}"); clear(dev)
close_dev(dev)

time.sleep(0.5)

# ── Test 3: 0xD8 exact sizes 9–15 ────────────────────────────────────────────
print("\n=== 3. CMD 0xD8 — sizes 9 to 15 ===")
for size in range(9, 16):
    dev = open_dev()
    try:
        cdb  = bytes([0xD8, 0, 0, 0, 0, size, 0, 0])
        data, st, res = do_cmd(dev, tag, cdb, size, 0x80, timeout=2000)
        tag += 1
        print(f"  size={size}: status={st} residue={res} data={data.hex()}")
        close_dev(dev)
        break
    except usb.core.USBTimeoutError:
        print(f"  size={size}: TIMEOUT")
        clear(dev)
    except usb.core.USBError as e:
        print(f"  size={size}: {e}")
        clear(dev)
    close_dev(dev)
    time.sleep(0.3)

time.sleep(0.5)

# ── Test 4: READ(10) on LUN 0 LBA 0 (standard SCSI) ─────────────────────────
print("\n=== 4. READ(10) on LUN 0 LBA 0 ===")
dev = open_dev()
try:
    # READ(10): opcode=0x28, lba=0, length=1 block (512 bytes)
    cdb  = bytes([0x28, 0, 0, 0, 0, 0, 0, 0, 1, 0])
    data, st, res = do_cmd(dev, tag, cdb, 512, 0x80, lun=0, timeout=3000)
    tag += 1
    nonzero = [(i, data[i]) for i in range(len(data)) if data[i] != 0]
    print(f"  status={st} residue={res}")
    print(f"  first 32 bytes: {data[:32].hex()}")
    print(f"  non-zero positions: {nonzero[:16]}")
except Exception as e:
    print(f"  ERROR: {e}"); clear(dev)
close_dev(dev)

time.sleep(0.5)

# ── Test 5: READ(10) LBA 0,1,2 ───────────────────────────────────────────────
print("\n=== 5. READ(10) LBA 1 and 2 ===")
for lba in [1, 2]:
    dev = open_dev()
    try:
        cdb  = bytes([0x28, 0, 0, 0, 0, lba, 0, 0, 1, 0])
        data, st, res = do_cmd(dev, tag, cdb, 512, 0x80, lun=0, timeout=3000)
        tag += 1
        nonzero = [(i, data[i]) for i in range(len(data)) if data[i] != 0]
        print(f"  LBA {lba}: status={st} first32={data[:32].hex()} nonzero={nonzero[:8]}")
    except Exception as e:
        print(f"  LBA {lba}: ERROR {e}"); clear(dev)
    close_dev(dev)
    time.sleep(0.3)

print("\nDone.")
