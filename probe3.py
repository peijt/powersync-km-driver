#!/usr/bin/env python3
"""Probe3: try 512-byte reads and vendor commands — run with sudo"""
import struct, time, sys

try:
    import usb.core, usb.util
except ImportError:
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.11/site-packages")
    import usb.core, usb.util

VID, PID  = 0x0ea0, 0x2213
EP_OUT, EP_IN, INTF = 0x02, 0x81, 0
CBW_SIG = 0x43425355

def open_dev():
    dev = usb.core.find(idVendor=VID, idProduct=PID)
    if not dev: raise RuntimeError("Device not found")
    if dev.is_kernel_driver_active(INTF):
        dev.detach_kernel_driver(INTF)
    dev.set_configuration()
    usb.util.claim_interface(dev, INTF)
    return dev

def close_dev(dev):
    try: dev.clear_halt(EP_IN)
    except: pass
    try: dev.clear_halt(EP_OUT)
    except: pass
    try: usb.util.release_interface(dev, INTF)
    except: pass
    try: dev.attach_kernel_driver(INTF)
    except: pass

def cbw(tag, dlen, flags, lun, cdb):
    c = cdb[:16].ljust(16, b'\x00')
    return struct.pack('<IIIBBBB16s', CBW_SIG, tag, dlen, flags, lun&0xf, len(cdb)&0x1f, 0, c)

def cmd(dev, tag, cdb, dlen, flags, lun=0, out_data=None, timeout=3000):
    dev.write(EP_OUT, cbw(tag, dlen, flags, lun, cdb), timeout=timeout)
    data = b""
    if flags == 0x80 and dlen > 0:
        data = bytes(dev.read(EP_IN, dlen, timeout=timeout))
    elif flags == 0x00 and out_data:
        dev.write(EP_OUT, out_data, timeout=timeout)
    csw = bytes(dev.read(EP_IN, 13, timeout=timeout))
    _, rtag, residue, status = struct.unpack('<IIIB', csw)
    return data, status, residue

tag = 1

def run(label, fn):
    global tag
    print(f"\n=== {label} ===")
    dev = open_dev()
    try:
        fn(dev)
    except Exception as e:
        print(f"  ERROR: {e}")
    close_dev(dev)
    time.sleep(0.4)

# ── 1. 0xD8 with 512-byte buffer, CDB size field = 0 ─────────────────────────
def t1(dev):
    global tag
    cdb  = bytes([0xD8, 0, 0, 0, 0, 0, 0, 0])
    data, st, res = cmd(dev, tag, cdb, 512, 0x80)
    tag += 1
    nz = [(i, data[i]) for i in range(len(data)) if data[i]]
    print(f"  status={st} residue={res} got={len(data)}B")
    print(f"  first 32: {data[:32].hex()}")
    print(f"  nonzero:  {nz[:16]}")
run("0xD8 with 512-byte buffer, CDB[4:5]=0", t1)

# ── 2. 0xD8 with 512-byte buffer, CDB size = 512 ─────────────────────────────
def t2(dev):
    global tag
    cdb  = bytes([0xD8, 0, 0, 0, 0x02, 0x00, 0, 0])
    data, st, res = cmd(dev, tag, cdb, 512, 0x80)
    tag += 1
    nz = [(i, data[i]) for i in range(len(data)) if data[i]]
    print(f"  status={st} residue={res} got={len(data)}B")
    print(f"  first 32: {data[:32].hex()}")
    print(f"  nonzero:  {nz[:16]}")
run("0xD8 with 512-byte buffer, CDB size=512", t2)

# ── 3. READ(10) LBA 0 directly ────────────────────────────────────────────────
def t3(dev):
    global tag
    cdb  = bytes([0x28, 0, 0,0,0,0, 0, 0,1, 0])
    data, st, res = cmd(dev, tag, cdb, 512, 0x80, lun=0)
    tag += 1
    nz = [(i, data[i]) for i in range(len(data)) if data[i]]
    print(f"  status={st} residue={res}")
    print(f"  first 32: {data[:32].hex()}")
    print(f"  nonzero:  {nz[:16]}")
run("READ(10) LUN 0 LBA 0", t3)

# ── 4. WRITE(10) a ping to LBA 0, then read back ─────────────────────────────
def t4(dev):
    global tag
    ping = b'MACTOPING' + b'\x00' * 503
    cdb_w = bytes([0x2A, 0, 0,0,0,0, 0, 0,1, 0])
    d, st, res = cmd(dev, tag, cdb_w, 512, 0x00, lun=0, out_data=ping)
    tag += 1
    print(f"  WRITE status={st} residue={res}")
    time.sleep(0.2)
    cdb_r = bytes([0x28, 0, 0,0,0,0, 0, 0,1, 0])
    data, st2, res2 = cmd(dev, tag, cdb_r, 512, 0x80, lun=0)
    tag += 1
    print(f"  READ  status={st2} first16={data[:16].hex()}")
    print(f"  Ping visible after write: {'MACTOPING' in data.decode('latin1')}")
run("WRITE ping to LBA 0 then READ back", t4)

# ── 5. Other vendor opcodes ───────────────────────────────────────────────────
def t5(dev):
    global tag
    for opcode in [0xDA, 0xDB, 0xDC, 0xC0, 0xC1, 0xF0]:
        cdb = bytes([opcode, 0, 0, 0, 0, 0, 0, 0])
        try:
            d, st, res = cmd(dev, tag, cdb, 0, 0x00)
            tag += 1
            print(f"  0x{opcode:02X}: status={st} residue={res}  ← accepted")
        except Exception as e:
            tag += 1
            print(f"  0x{opcode:02X}: {e}")
        time.sleep(0.1)
run("Other vendor opcodes", t5)

print("\nDone.")
