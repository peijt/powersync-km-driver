#!/usr/bin/env python3
"""Probe4: test accepted opcodes with data — run via run_probe4.sh"""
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
    for ep in [EP_IN, EP_OUT]:
        try: dev.clear_halt(ep)
        except: pass
    try: usb.util.release_interface(dev, INTF)
    except: pass
    try: dev.attach_kernel_driver(INTF)
    except: pass

def cbw(tag, dlen, flags, lun, cdb):
    c = cdb[:16].ljust(16, b'\x00')
    return struct.pack('<IIIBBBB16s', CBW_SIG, tag, dlen, flags, lun&0xf, len(cdb)&0x1f, 0, c)

def do_in(dev, tag, cdb, dlen, lun=0, timeout=2000):
    """Send CDB, receive dlen bytes IN."""
    dev.write(EP_OUT, cbw(tag, dlen, 0x80, lun, cdb), timeout=timeout)
    data = bytes(dev.read(EP_IN, dlen, timeout=timeout))
    csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
    _, _, residue, status = struct.unpack('<IIIB', csw)
    return data, status, residue

def do_out(dev, tag, cdb, payload, lun=0, timeout=2000):
    """Send CDB + payload OUT."""
    dlen = len(payload)
    dev.write(EP_OUT, cbw(tag, dlen, 0x00, lun, cdb), timeout=timeout)
    dev.write(EP_OUT, payload, timeout=timeout)
    csw  = bytes(dev.read(EP_IN, 13, timeout=timeout))
    _, _, residue, status = struct.unpack('<IIIB', csw)
    return status, residue

tag = 1

print("=== Probe accepted opcodes with IN data ===")
for opcode in [0xDA, 0xDB, 0xDC, 0xC0, 0xC1, 0xF0, 0xD8, 0xD9]:
    for size in [8, 12, 16, 32, 64, 512, 552]:
        dev = open_dev()
        try:
            cdb  = bytes([opcode, 0, 0, 0, (size>>8)&0xff, size&0xff, 0, 0])
            data, st, res = do_in(dev, tag, cdb, size)
            tag += 1
            nz = [i for i in range(len(data)) if data[i]]
            print(f"  0x{opcode:02X} IN  size={size:4d}: status={st} residue={res} "
                  f"nonzero={nz[:6]} first16={data[:16].hex()}")
            close_dev(dev)
            break   # found working size, move to next opcode
        except usb.core.USBTimeoutError:
            pass
        except usb.core.USBError as e:
            if 'Overflow' not in str(e): pass
        tag += 1
        close_dev(dev)
        time.sleep(0.2)

print("\n=== Probe accepted opcodes with OUT data ===")
payload = b'\xAA\xBB\xCC\xDD' * 138   # 552 bytes
for opcode in [0xDA, 0xDB, 0xDC, 0xC0, 0xC1, 0xF0]:
    for size in [8, 16, 64, 512, 552]:
        dev = open_dev()
        try:
            cdb  = bytes([opcode, 0, 0, 0, (size>>8)&0xff, size&0xff, 0, 0])
            st, res = do_out(dev, tag, cdb, payload[:size])
            tag += 1
            print(f"  0x{opcode:02X} OUT size={size:4d}: status={st} residue={res}")
            close_dev(dev)
            break
        except usb.core.USBTimeoutError:
            pass
        except Exception as e:
            pass
        tag += 1
        close_dev(dev)
        time.sleep(0.2)

print("\n=== 0xD8 with large buffers (600, 552) ===")
for size in [552, 600, 1024]:
    dev = open_dev()
    try:
        cdb  = bytes([0xD8, 0, 0, 0, (size>>8)&0xff, size&0xff, 0, 0])
        data, st, res = do_in(dev, tag, cdb, size, timeout=3000)
        tag += 1
        nz = [i for i in range(len(data)) if data[i]]
        print(f"  0xD8 size={size}: status={st} residue={res} nonzero={nz[:8]}")
        print(f"  first 32: {data[:32].hex()}")
    except Exception as e:
        tag += 1
        print(f"  0xD8 size={size}: {e}")
    close_dev(dev)
    time.sleep(0.3)

print("\nDone.")
