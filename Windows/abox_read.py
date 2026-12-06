#!/usr/bin/env python3
"""Read-only tool for the Amazing Box 2 (USB 0dc0:0012) on Linux.

Protocol decoded from the vendor's amazingboxii.exe (v4.6.1.1). Only two
commands are implemented, and neither writes to a card:
  0x01  status   -> 1 byte, one bit per slot (1 = empty) -- observed on hardware
  0x02  read     -> [0x02, slotmask, len_hi, len_lo, addr (4 bytes, big-endian)],
                    then `len` bytes come back (the vendor software uses len <= 0x1000)

slotmask is one-hot: 1 = slot 1, 2 = slot 2, 4 = slot 3, 8 = slot 4 (inferred
from the vendor code; only slot 1 has been tried on real hardware).

Usage:
  python3 abox_read.py status
  python3 abox_read.py read --slot 1 --addr 0 --len 64
  python3 abox_read.py dump --slot 1 --size 65536 --out card_slot1.bin
Needs: python3-usb and the udev rule from earlier (or run with sudo).
The box must not be attached to a VM.
"""
import argparse
import sys

EP_OUT, EP_IN = 0x02, 0x81
MAX_CHUNK = 0x1000  # largest request the vendor software ever makes


def read_header(slot_mask: int, addr: int, length: int) -> bytes:
    if not 1 <= length <= 0xFFFF:
        raise ValueError("length must be 1..65535")
    return bytes([0x02, slot_mask & 0xFF, (length >> 8) & 0xFF, length & 0xFF]) + addr.to_bytes(4, "big")


def open_device():
    import usb.core
    dev = usb.core.find(idVendor=0x0DC0, idProduct=0x0012)
    if dev is None:
        raise SystemExit("device not found (is it unplugged, or attached to the VM?)")
    dev.set_configuration()
    return dev


def drain(dev):
    import usb.core
    while True:
        try:
            dev.read(EP_IN, 64, timeout=100)
        except usb.core.USBTimeoutError:
            return


def status(dev) -> int:
    drain(dev)
    dev.write(EP_OUT, b"\x01", timeout=3000)
    return bytes(dev.read(EP_IN, 64, timeout=3000))[0]


def read_block(dev, slot_mask: int, addr: int, length: int) -> bytes:
    out = b""
    while length > 0:
        n = min(length, MAX_CHUNK)
        drain(dev)
        dev.write(EP_OUT, read_header(slot_mask, addr, n), timeout=3000)
        got = b""
        while len(got) < n:
            got += bytes(dev.read(EP_IN, min(n - len(got), MAX_CHUNK), timeout=5000))
        out += got
        addr += n
        length -= n
    return out


def hexdump(data: bytes, base: int = 0):
    for i in range(0, len(data), 16):
        row = data[i:i + 16]
        print(f"{base + i:08x}  {row.hex(' '):<47}  {''.join(chr(b) if 32 <= b < 127 else '.' for b in row)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    for name in ("read", "dump"):
        p = sub.add_parser(name)
        p.add_argument("--slot", type=int, default=1, choices=[1, 2, 3, 4])
        p.add_argument("--addr", type=lambda s: int(s, 0), default=0)
        if name == "read":
            p.add_argument("--len", type=lambda s: int(s, 0), default=64)
        else:
            p.add_argument("--size", type=lambda s: int(s, 0), required=True)
            p.add_argument("--out", required=True)
    a = ap.parse_args()

    dev = open_device()
    st = status(dev)
    print(f"status byte: {st:#04x} ({st:08b}); slots with a card: "
          f"{[i + 1 for i in range(4) if not st & (1 << i)] or 'none'}")
    if a.cmd == "status":
        return
    mask = 1 << (a.slot - 1)
    if st & mask:
        print(f"warning: slot {a.slot} reports empty", file=sys.stderr)
    if a.cmd == "read":
        hexdump(read_block(dev, mask, a.addr, a.len), a.addr)
    else:
        data = read_block(dev, mask, a.addr, a.size)
        with open(a.out, "wb") as f:
            f.write(data)
        print(f"wrote {len(data)} bytes to {a.out}")


if __name__ == "__main__":
    main()
