#!/usr/bin/env python3
"""Probe OTI device via PyUSB - run with: python3 probe_usb.py"""
import sys

try:
    import usb.core
    import usb.util
except ImportError:
    # Try venv path
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.11/site-packages")
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.12/site-packages")
    sys.path.insert(0, "/Users/james/powersync-driver/.venv/lib/python3.13/site-packages")
    import usb.core
    import usb.util

VID = 0x0ea0
PID = 0x2213

dev = usb.core.find(idVendor=VID, idProduct=PID)
if dev is None:
    print("ERROR: OTI device not found")
    sys.exit(1)

print(f"Found: {dev.manufacturer or 'OTI'} - {dev.product or 'PowersyncKMLink'}")
print(f"  VID=0x{dev.idVendor:04x} PID=0x{dev.idProduct:04x}")
print(f"  Speed: {dev.speed}")
print(f"  Configurations: {dev.bNumConfigurations}")

cfg = dev.get_active_configuration()
print(f"\nActive config: {cfg.bConfigurationValue}")
print(f"  Interfaces: {cfg.bNumInterfaces}")

for intf in cfg:
    print(f"\n  Interface {intf.bInterfaceNumber} alt={intf.bAlternateSetting}")
    print(f"    Class: {intf.bInterfaceClass} SubClass: {intf.bInterfaceSubClass} Protocol: {intf.bInterfaceProtocol}")
    for ep in intf:
        direction = "IN" if usb.util.endpoint_direction(ep.bEndpointAddress) == usb.util.ENDPOINT_IN else "OUT"
        ep_type   = ["Control","Isochronous","Bulk","Interrupt"][usb.util.endpoint_type(ep.bmAttributes)]
        print(f"    EP 0x{ep.bEndpointAddress:02x} {direction} {ep_type} maxpkt={ep.wMaxPacketSize}")

# Try to claim interface 0
print("\nTrying to claim interface 0...")
try:
    if dev.is_kernel_driver_active(0):
        print("  Kernel driver active on interface 0")
        try:
            dev.detach_kernel_driver(0)
            print("  Kernel driver detached!")
        except Exception as e:
            print(f"  Cannot detach kernel driver: {e}")
    else:
        print("  No kernel driver on interface 0")

    usb.util.claim_interface(dev, 0)
    print("  Interface 0 claimed successfully!")
    usb.util.release_interface(dev, 0)
    print("  Interface 0 released.")
except Exception as e:
    print(f"  Claim failed: {e}")

print("\nDone.")
