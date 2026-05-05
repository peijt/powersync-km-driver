#!/usr/bin/env python3
"""Probe8: test write/read on data sectors, find shared communication channel"""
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

tag = [1]

def clr():
    for ep in [EP_IN, EP_OUT]:
        try: dev.clear_halt(ep)
        except: pass

def cbw(dlen, flags, lun, cdb):
    t = tag[0]; tag[0] += 1
    c = cdb[:16].ljust(16, b'\x00')
    return struct.pack('<IIIBBB16s', CBW_SIG, t, dlen, flags, lun&0xf, len(cdb)&0x1f, c)

def read_lba(lba, lun=0):
    cdb = bytes([0x28, 0, (lba>>24)&0xff, (lba>>16)&0xff,
                 (lba>>8)&0xff, lba&0xff, 0, 0, 1, 0])
    try:
        dev.write(EP_OUT, cbw(512, 0x80, lun, cdb), timeout=3000)
        data = bytes(dev.read(EP_IN, 512, timeout=3000))
        csw  = bytes(dev.read(EP_IN, 13, timeout=3000))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return data, st
    except Exception as e:
        clr(); return None, str(e)

def write_lba(lba, payload, lun=0):
    cdb = bytes([0x2A, 0, (lba>>24)&0xff, (lba>>16)&0xff,
                 (lba>>8)&0xff, lba&0xff, 0, 0, 1, 0])
    try:
        dev.write(EP_OUT, cbw(512, 0x00, lun, cdb), timeout=3000)
        dev.write(EP_OUT, payload[:512].ljust(512, b'\x00'), timeout=3000)
        csw  = bytes(dev.read(EP_IN, 13, timeout=3000))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return st
    except Exception as e:
        clr(); return str(e)

def sync():
    """SYNCHRONIZE CACHE — flush write buffer to media."""
    cdb = bytes([0x35, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    try:
        dev.write(EP_OUT, cbw(0, 0x00, 0, cdb), timeout=3000)
        csw  = bytes(dev.read(EP_IN, 13, timeout=3000))
        _, _, _, st = struct.unpack('<IIIB', csw)
        return st
    except Exception as e:
        clr(); return str(e)

# ── 1. Read several LBAs to understand disk layout ───────────────────────────
print("=== Read LBA layout ===")
for lba in [0, 1, 2, 3, 33, 100, 500, 1000, 2000, 2051]:
    data, st = read_lba(lba)
    if data:
        nz   = sum(1 for b in data if b)
        head = data[:8].hex()
        print(f"  LBA {lba:4d}: status={st} nonzero={nz:3d}/512  head={head}")
    else:
        print(f"  LBA {lba:4d}: {st}")

# ── 2. Write to data LBAs and read back ──────────────────────────────────────
print("\n=== Write/read test on data sectors ===")
marker = b'MACPING!' + b'\x00' * 504
for lba in [33, 100, 500, 1000, 2000]:
    st_w = write_lba(lba, marker)
    if st_w != 0:
        print(f"  LBA {lba}: WRITE failed ({st_w}), skip")
        continue
    st_s = sync()
    time.sleep(0.1)
    data, st_r = read_lba(lba)
    if data:
        found = b'MACPING!' in data
        print(f"  LBA {lba}: WRITE={st_w} SYNC={st_s} READ={st_r} ping_persists={found}")
        if found:
            print(f"    *** LBA {lba} is writable and readable! Use as channel. ***")
    else:
        print(f"  LBA {lba}: READ failed ({st_r})")
    time.sleep(0.1)

# ── 3. Write to LBA 100, then check via FAT12 mount ─────────────────────────
print("\n=== Write protocol marker to LBA 100 ===")
import struct as _s
payload = b'\x00' * 512
# Write a recognisable marker at LBA 100
marker2 = b'OTI2213\x00' + _s.pack('<I', 0xDEADBEEF) + b'\x00' * 500
st = write_lba(100, marker2)
print(f"  Write status: {st}")
sync()

# ── 4. Read back to confirm ───────────────────────────────────────────────────
data, st = read_lba(100)
if data:
    found = b'OTI2213' in data
    print(f"  Read back: found marker = {found}  head={data[:16].hex()}")
else:
    print(f"  Read failed: {st}")

# ── 5. Leave marker, remount FAT12, check if visible ────────────────────────
print("\n=== Restoring kernel driver — will remount FAT12 ===")
usb.util.release_interface(dev, INTF)
dev.attach_kernel_driver(INTF)
time.sleep(1)

import subprocess
subprocess.run(['diskutil', 'mount', '/dev/disk2'], capture_output=True)
time.sleep(0.5)

import os
vl = '/Volumes/Untitled'
if os.path.exists(vl):
    print(f"  FAT12 remounted at {vl}")
    # Read raw sector 100 via the FAT12 device
    try:
        with open('/dev/disk2', 'rb') as f:
            f.seek(100 * 512)
            sector = f.read(512)
        found = b'OTI2213' in sector
        print(f"  Sector 100 via /dev/disk2: marker found = {found}")
        print(f"  First 16 bytes: {sector[:16].hex()}")
    except Exception as e:
        print(f"  Raw read: {e}")
else:
    print("  FAT12 did not remount")

print("\nDone.")
