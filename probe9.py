#!/usr/bin/env python3
"""Probe9: Test OTI vendor commands D9/2A (send) and D9/28 (recv) with OT signature"""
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
    return struct.pack('<IIIBBB16s', CBW_SIG, t, dlen, flags, lun & 0xf, len(cdb) & 0x1f, c)

def vendor_send(sub1, sub2, data=b'', extra_cdb=None):
    """Send vendor command D9 sub1 sub2 ... OT with optional data payload."""
    cdb = bytes([0xD9, sub1, sub2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x4F, 0x54])
    dlen = len(data)
    flags = 0x00  # data-out
    try:
        dev.write(EP_OUT, cbw(dlen, flags, 0, cdb), timeout=3000)
        if dlen > 0:
            dev.write(EP_OUT, data, timeout=3000)
        csw = bytes(dev.read(EP_IN, 13, timeout=3000))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return st, res
    except Exception as e:
        clr(); return None, str(e)

def vendor_recv(sub1, sub2, recv_len):
    """Send vendor command D9 sub1 sub2 ... OT and receive data."""
    cdb = bytes([0xD9, sub1, sub2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x4F, 0x54])
    flags = 0x80  # data-in
    try:
        dev.write(EP_OUT, cbw(recv_len, flags, 0, cdb), timeout=3000)
        data = bytes(dev.read(EP_IN, recv_len, timeout=3000))
        csw = bytes(dev.read(EP_IN, 13, timeout=3000))
        _, _, res, st = struct.unpack('<IIIB', csw)
        return data, st
    except Exception as e:
        clr(); return None, str(e)

# Also test D8 commands with OT signature
def d8_cmd(sub1, sub2=0, sub3=0, sub4=0, recv_len=0):
    """D8 vendor command with OT signature."""
    cdb = bytes([0xD8, sub1, sub2, sub3, sub4, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x4F, 0x54])
    if recv_len > 0:
        flags = 0x80
        try:
            dev.write(EP_OUT, cbw(recv_len, flags, 0, cdb), timeout=3000)
            data = bytes(dev.read(EP_IN, recv_len, timeout=3000))
            csw = bytes(dev.read(EP_IN, 13, timeout=3000))
            _, _, res, st = struct.unpack('<IIIB', csw)
            return data, st
        except Exception as e:
            clr(); return None, str(e)
    else:
        try:
            dev.write(EP_OUT, cbw(0, 0x00, 0, cdb), timeout=3000)
            csw = bytes(dev.read(EP_IN, 13, timeout=3000))
            _, _, res, st = struct.unpack('<IIIB', csw)
            return st, res
        except Exception as e:
            clr(); return None, str(e)

print("=== Test D8 commands with OT signature ===")
# D8 01 = SetRemoteHostStatus
st, res = d8_cmd(0x01, 0x01, 0x00, 0x00)
print(f"  D8 01 01 (SetRemoteHostStatus=1): status={st} res={res}")
time.sleep(0.1)

# D8 GetDeviceMode - let's try D8 with recv
data, st = d8_cmd(0x02, recv_len=4)
print(f"  D8 02 (GetDeviceMode recv 4): status={st} data={data.hex() if data else None}")
time.sleep(0.1)

print("\n=== Test D9 2A (send data) with OT signature ===")
# Send a small test payload
test_data = b'HELLO_OTI' + b'\x00' * 11  # 20 bytes
st, res = vendor_send(0x2A, 0xFF, test_data)
print(f"  D9 2A FF (send 20 bytes): status={st} res={res}")
time.sleep(0.1)

print("\n=== Test D9 28 (recv data) with OT signature ===")
data, st = vendor_recv(0x28, 0x64, 20)
print(f"  D9 28 64 (recv 20 bytes): status={st}")
if data:
    nz = sum(1 for b in data if b)
    print(f"    data ({len(data)} bytes, {nz} nonzero): {data[:20].hex()}")
time.sleep(0.1)

# Try recv with different sizes
print("\n=== Try D9 28 with different sizes ===")
for sz in [4, 8, 16, 20, 40, 552]:
    data, st = vendor_recv(0x28, 0x64, sz)
    if data is not None:
        nz = sum(1 for b in data if b)
        print(f"  D9 28 64 recv {sz:3d} bytes: status={st} nonzero={nz} head={data[:8].hex()}")
    else:
        print(f"  D9 28 64 recv {sz:3d} bytes: {st}")
    time.sleep(0.05)

# Try sending a full TXLINE packet (10 uint32 header + 512 bytes data = 552 bytes)
print("\n=== Send full TXLINE packet (552 bytes) ===")
header = struct.pack('<10I', 1, 0, 0, 552, 0, 0, 0, 0, 0, 0)  # 10 uint32
payload = b'MACPING!' + b'\x00' * 504
txline = header + payload
st, res = vendor_send(0x2A, 0xFF, txline)
print(f"  D9 2A FF (send 552 bytes): status={st} res={res}")
time.sleep(0.5)

# Read back
data, st = vendor_recv(0x28, 0x64, 552)
if data is not None:
    found = b'MACPING!' in data
    print(f"  D9 28 64 (recv 552 bytes): status={st} ping_found={found} head={data[:16].hex()}")
else:
    print(f"  D9 28 64 recv: {st}")

print("\nDone.")
usb.util.release_interface(dev, INTF)
try:
    dev.attach_kernel_driver(INTF)
except:
    pass
