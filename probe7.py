#!/usr/bin/env python3
"""Probe7: standard SCSI commands with correct 31-byte CBW"""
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

def do_in(cdb, size, lun=0, timeout=3000):
    try:
        dev.write(EP_OUT, cbw(size, 0x80, lun, cdb), timeout=timeout)
        data = bytes(dev.read(EP_IN, size, timeout=timeout))
        csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return data, st, res
    except Exception as e:
        clr(); return None, str(e), 0

def do_out(cdb, payload, lun=0, timeout=3000):
    try:
        size = len(payload)
        dev.write(EP_OUT, cbw(size, 0x00, lun, cdb), timeout=timeout)
        dev.write(EP_OUT, payload, timeout=timeout)
        csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return st, res
    except Exception as e:
        clr(); return str(e), 0

def do_nodata(cdb, lun=0, timeout=3000):
    try:
        dev.write(EP_OUT, cbw(0, 0x00, lun, cdb), timeout=timeout)
        csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return st, res
    except Exception as e:
        clr(); return str(e), 0

# ── 1. TEST UNIT READY ────────────────────────────────────────────────────────
print("=== TEST UNIT READY (0x00) ===")
for lun in [0, 1]:
    st, res = do_nodata(bytes([0x00]*6), lun=lun)
    print(f"  LUN {lun}: status={st} residue={res}")

# ── 2. READ CAPACITY ──────────────────────────────────────────────────────────
print("\n=== READ CAPACITY (0x25) ===")
for lun in [0, 1]:
    cdb  = bytes([0x25, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    data, st, res = do_in(cdb, 8, lun=lun)
    if data:
        lba  = struct.unpack('>I', data[:4])[0]
        bsz  = struct.unpack('>I', data[4:8])[0]
        print(f"  LUN {lun}: max_lba={lba} block_size={bsz} "
              f"total={(lba+1)*bsz//1024}KB")
    else:
        print(f"  LUN {lun}: {st}")

# ── 3. READ(10) LBA 0 ─────────────────────────────────────────────────────────
print("\n=== READ(10) LBA 0, LUN 0 ===")
cdb  = bytes([0x28, 0, 0,0,0,0, 0, 0,1, 0])
data, st, res = do_in(cdb, 512, lun=0)
if data:
    nz = [(i,data[i]) for i in range(len(data)) if data[i]]
    print(f"  status={st} residue={res}")
    print(f"  first 32 bytes: {data[:32].hex()}")
    print(f"  nonzero positions: {nz[:12]}")
else:
    print(f"  {st}")

# ── 4. WRITE ping to LBA 0 ────────────────────────────────────────────────────
print("\n=== WRITE 'MACPING' to LBA 0 ===")
ping = b'MACPING!' + b'\x00' * 504
cdb  = bytes([0x2A, 0, 0,0,0,0, 0, 0,1, 0])
st, res = do_out(cdb, ping, lun=0)
print(f"  WRITE status={st} residue={res}")

time.sleep(0.3)

# ── 5. READ back LBA 0 ────────────────────────────────────────────────────────
print("\n=== READ back LBA 0 ===")
cdb  = bytes([0x28, 0, 0,0,0,0, 0, 0,1, 0])
data, st, res = do_in(cdb, 512, lun=0)
if data:
    found = b'MACPING!' in data
    print(f"  status={st}  'MACPING!' found: {found}")
    print(f"  first 32: {data[:32].hex()}")
else:
    print(f"  {st}")

# ── 6. Vendor 0xD8 with correct CBW ─────────────────────────────────────────
print("\n=== Vendor 0xD8 (correct CBW) ===")
cdb  = bytes([0xD8, 0, 0, 0, 0, 8, 0, 0])
data, st, res = do_in(cdb, 8, lun=0, timeout=2000)
if data:
    print(f"  status={st} data={data.hex()}")
else:
    print(f"  {st}")

usb.util.release_interface(dev, INTF)
dev.attach_kernel_driver(INTF)
print("\nDone.")
