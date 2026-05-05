#!/usr/bin/env python3
"""Probe5: single device session, fast scan — run via run_probe5.sh"""
import struct, time, sys

try:
    import usb.core, usb.util
except ImportError:
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.11/site-packages")
    import usb.core, usb.util

VID, PID  = 0x0ea0, 0x2213
EP_OUT, EP_IN, INTF = 0x02, 0x81, 0
CBW_SIG = 0x43425355

# ── Open once ─────────────────────────────────────────────────────────────────
dev = usb.core.find(idVendor=VID, idProduct=PID)
if not dev:
    print("Device not found"); sys.exit(1)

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
    return struct.pack('<IIIBBBB16s', CBW_SIG, t, dlen, flags, lun&0xf, len(cdb)&0x1f, 0, c)

def do_in(cdb, size, timeout=1000):
    try:
        dev.write(EP_OUT, cbw(size, 0x80, 0, cdb), timeout=timeout)
        data = bytes(dev.read(EP_IN, size, timeout=timeout))
        csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return data, st, res
    except usb.core.USBTimeoutError:
        clr(); return None, 'TIMEOUT', 0
    except usb.core.USBError as e:
        clr()
        if 'Overflow' in str(e): return None, 'OVERFLOW', 0
        if 'Pipe' in str(e):     return None, 'STALL', 0
        return None, str(e), 0

def do_out(cdb, payload, timeout=1000):
    try:
        size = len(payload)
        dev.write(EP_OUT, cbw(size, 0x00, 0, cdb), timeout=timeout)
        dev.write(EP_OUT, payload, timeout=timeout)
        csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return st, res
    except usb.core.USBTimeoutError:
        clr(); return 'TIMEOUT', 0
    except usb.core.USBError as e:
        clr(); return str(e), 0

# ── 1. IN scan ────────────────────────────────────────────────────────────────
print("=== IN scan (512 bytes, 1s timeout) ===")
for op in [0xC0,0xC1,0xC2,0xDA,0xDB,0xDC,0xDD,0xD8,0xD9,0xE0,0xF0,0xF1]:
    cdb  = bytes([op,0,0,0,0x02,0x00,0,0])
    data, st, res = do_in(cdb, 512)
    if data is not None:
        nz = [i for i in range(len(data)) if data[i]]
        print(f"  0x{op:02X}: OK  status={st} res={res} nonzero={nz[:6]} head={data[:16].hex()}")
    else:
        print(f"  0x{op:02X}: {st}")
    time.sleep(0.05)

# ── 2. OUT scan ───────────────────────────────────────────────────────────────
print("\n=== OUT scan (512 bytes) ===")
payload = bytes(range(256)) * 2
for op in [0xC0,0xC1,0xDA,0xDB,0xDC,0xD9,0xF0]:
    cdb = bytes([op,0,0,0,0x02,0x00,0,0])
    st, res = do_out(cdb, payload)
    print(f"  0x{op:02X}: status={st} res={res}")
    time.sleep(0.05)

# ── 3. Round-trip: OUT then IN ───────────────────────────────────────────────
print("\n=== Round-trip pairs ===")
ping = b'MACPING!' + b'\x00' * 504
for send_op, recv_op in [(0xDA,0xDA),(0xDB,0xDA),(0xDA,0xDB),(0xDC,0xDA)]:
    cdb_out = bytes([send_op,0,0,0,0x02,0x00,0,0])
    cdb_in  = bytes([recv_op,0,0,0,0x02,0x00,0,0])
    st_out, _ = do_out(cdb_out, ping)
    time.sleep(0.1)
    data, st_in, _ = do_in(cdb_in, 512)
    echoed = 'MACPING!' in (data or b'').decode('latin1')
    print(f"  OUT 0x{send_op:02X}→{st_out}  IN 0x{recv_op:02X}→{st_in}  echo={echoed}")

# ── Close ─────────────────────────────────────────────────────────────────────
usb.util.release_interface(dev, INTF)
dev.attach_kernel_driver(INTF)
print("\nDone. Kernel driver restored.")
