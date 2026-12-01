#!/usr/bin/env python3
"""Read or program the PCsensor 3553:b001 single pedal, without ElfKey."""

import argparse
import sys
import time

if sys.platform == "linux":
    try:
        import hidraw as hid
    except ImportError:
        # Arch's 0.14 binding names its hidraw-only extension "hid".
        import hid
else:
    import hid


VENDOR = 0x3553
PRODUCT = 0xB001
# The single pedal uses slot 2, not slot 1. Type 1 holds the key until release.
F13 = bytes([8, 1, 0, 0x68, 0, 0, 0, 0])


def send(device, payload):
    # B001's configuration interface has unnumbered eight-byte reports.
    # HIDAPI requires a zero report-ID prefix, which is not part of the payload.
    report = bytes([0]) + bytes(payload)
    if device.write(report) != len(report):
        raise ValueError("Incomplete HID write; configuration may be unchanged")
    time.sleep(0.03)


def read_config(device):
    send(device, [1, 0x82, 8, 2, 0, 0, 0, 0])
    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline:
        response = bytes(device.read(64, 200))
        if not response or response[:2] == bytes([0x81, 0x55]):
            continue
        # Refuse strings, macros and unfamiliar layouts before any setting write.
        if len(response) != 8 or response[0] != 8 or response[1] not in (1, 0x81):
            raise ValueError(f"Unsupported slot-2 configuration: {response.hex(' ')}")
        return response
    raise ValueError("Timed out reading slot 2; no configuration confirmed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "apply"))
    args = parser.parse_args()
    devices = [
        item
        for item in hid.enumerate(VENDOR, PRODUCT)
        if (item["usage_page"], item["usage"]) in ((1, 0), (0xFF00, 1))
    ]
    if len(devices) != 1:
        raise ValueError(
            f"Expected one 3553:b001 configuration interface, found {len(devices)}. "
            "Connect one pedal, close ElfKey, and check HID permissions. "
            "3553:b011 is a different, unsupported ID."
        )
    device = hid.device()
    try:
        device.open_path(devices[0]["path"])
        before = read_config(device)
        print(f"3553:b001 slot 2: {before.hex(' ')}", flush=True)
        if args.action == "status":
            print("F13 hold configured" if before == F13 else "Not configured as F13 hold")
            return
        if before == F13:
            print("F13 hold already configured; no setting write needed")
            return
        send(device, [1, 0x81, 8, 2, 0, 0, 0, 0])
        send(device, F13)
        after = read_config(device)
        if after != F13:
            raise ValueError(f"F13 read-back mismatch: {after.hex(' ')}")
        print("F13 hold saved and read back; verify a physical press and release")
    finally:
        device.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"footswitch-f13: {error}")
