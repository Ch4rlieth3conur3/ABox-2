#!/usr/bin/env python3
"""EXPERIMENTAL: write a 512 KB card image to an Amazing Box card (Brother/Baby Lock-type flat flash).

The erase/write sequence was decoded from the vendor's amazingboxii.exe (WriteCard routine at
0x408730, helpers at 0x41e3a0 and 0x41e580) and has NOT yet been tried on real hardware.
Use --simulate to exercise the whole flow against a software model of the box first.

Sequence (what the vendor software does for these cards, "mode" byte 0x40 ORed into the opcodes):
  1. 0x45 [slot]                  -> chip erase; poll the reply byte until it is non-zero
  2. for each 512-byte chunk of the image that is not all 0xFF:
       0x44 [slot, len_hi, len_lo, addr(4 bytes, big-endian)]  -> 1 ack byte
       512 data bytes                                           -> 1 status byte (0xFF = failure)
  3. (this tool, not the vendor) read the whole card back and compare it with the image.

Commands:
  verify  --image F [--slot 1]            read-only: compare the card with an image file
  write   --image F [--slot 1] [--execute] [--yes]
          without --execute it only reads the card, saves a backup and prints the plan.
Always makes a full backup of the card before erasing. If anything fails after the erase, restore with
  python3 abox_write.py write --image <that backup file> --execute
Needs python3-usb for real hardware. The box must not be attached to a VM.
"""
import argparse
import datetime
import os
import sys
import time

EP_OUT, EP_IN = 0x02, 0x81
CARD_SIZE = 0x80000
CHUNK = 0x200
MODE = 0x40
READ_MAX = 0x1000


class Timeout(Exception):
    pass


def header(cmd, slot_mask, length, addr):
    return bytes([cmd, slot_mask, (length >> 8) & 0xFF, length & 0xFF]) + addr.to_bytes(4, "big")


# ---------------------------------------------------------------- transports
def _backend():
    try:  # Windows: the libusb-package wheel bundles libusb-1.0.dll
        import libusb_package
        return libusb_package.get_libusb1_backend()
    except Exception:
        return None


def diagnose():
    """Plain-text report of what the USB stack can see; used when the box is not found."""
    import platform
    out = [f"Python {platform.python_version()} on {platform.platform()}"]
    try:
        import usb
        import usb.core
        out.append(f"pyusb {getattr(usb, '__version__', '?')}")
    except Exception as e:
        return "\n".join(out + [f"pyusb is not installed or cannot load: {e}"])
    try:
        import libusb_package
        out.append(f"libusb-package {getattr(libusb_package, '__version__', 'installed')}, library: "
                   f"{libusb_package.find_library('libusb-1.0') if hasattr(libusb_package, 'find_library') else '?'}")
    except Exception as e:
        out.append(f"libusb-package not available ({e})")
    be = _backend()
    out.append(f"libusb backend: {'loaded' if be else 'NOT loaded (pyusb will try its own search)'}")
    try:
        devs = list(usb.core.find(find_all=True, backend=be))
    except Exception as e:
        return "\n".join(out + [f"Cannot list USB devices: {type(e).__name__}: {e}"])
    out.append(f"USB devices visible to this program: {len(devs)}")
    target = None
    for d in devs:
        mark = ""
        if (d.idVendor, d.idProduct) == (0x0DC0, 0x0012):
            target, mark = d, "   <-- the Amazing Box"
        out.append(f"  {d.idVendor:04x}:{d.idProduct:04x}{mark}")
    if target is None:
        out.append("The box (0dc0:0012) is NOT in the list. On Windows this almost always means the WinUSB driver is "
                   "not attached to it: open Zadig, Options > List All Devices, select the entry with USB ID 0DC0 0012 "
                   "(if you only see 'Unknown Device', that is it), choose WinUSB and press Install/Replace Driver, "
                   "then replug. Also close the original Amazing Box software and check the cable/port.")
    else:
        try:
            target.set_configuration()
            out.append("The box was found and opened successfully.")
        except Exception as e:
            out.append(f"The box is visible but cannot be opened: {type(e).__name__}: {e}")
            out.append("That means another driver (not WinUSB) is attached. Use Zadig to Replace Driver with WinUSB.")
    return "\n".join(out)


class UsbBox:
    def __init__(self):
        import usb.core
        import usb.util
        self.usb = usb.core
        backend = _backend()
        self.dev = usb.core.find(idVendor=0x0DC0, idProduct=0x0012, backend=backend)
        if self.dev is None:
            raise SystemExit("device not found (unplugged, driver not set up, or attached to a VM?). "
                             "Use the Diagnose button for details.")
        try:
            self.dev.set_configuration()
        except NotImplementedError:
            raise SystemExit("the box is visible but its driver is not WinUSB. Use Zadig to Replace Driver with WinUSB.")
        except usb.core.USBError as e:
            if "access" in str(e).lower() or getattr(e, "errno", None) in (13, 5):
                raise SystemExit("no permission to use the box (Linux: run install.sh; Windows: install the WinUSB "
                                 "driver with Zadig, see README_WINDOWS.txt)")
            raise

    def _is_timeout(self, e):
        return isinstance(e, getattr(self.usb, "USBTimeoutError", ())) or getattr(e, "errno", None) in (110, 10060) \
            or "timeout" in str(e).lower() or "timed out" in str(e).lower()

    def write(self, data, timeout=5000):
        self.dev.write(EP_OUT, data, timeout=timeout)

    def read(self, n, timeout=5000):
        try:
            return bytes(self.dev.read(EP_IN, n, timeout=timeout))
        except self.usb.USBError as e:
            if self._is_timeout(e):
                raise Timeout()
            raise

    def drain(self):
        while True:
            try:
                self.read(64, timeout=100)
            except Timeout:
                return


class SimBox:
    """Software model of the box + a NOR-style flash (writes can only clear bits)."""

    def __init__(self, contents, fail_addr=None):
        self.mem = bytearray(contents.ljust(CARD_SIZE, b"\xff"))
        self.out = bytearray()
        self.pending = None
        self.fail_addr = fail_addr
        self.erased = 0

    def write(self, data, timeout=5000):
        data = bytes(data)
        if self.pending:
            addr, n = self.pending
            self.pending = None
            assert len(data) == n, "data length differs from header"
            if self.fail_addr == addr:
                self.out += b"\xff"
                return
            for i, b in enumerate(data):
                self.mem[addr + i] &= b
            self.out += b"\x01"
            return
        op = data[0] & 0x3F
        if op == 1 and len(data) == 1:
            self.out += b"\x0e"
        elif op == 2 and len(data) == 8:
            n, addr = (data[2] << 8) | data[3], int.from_bytes(data[4:8], "big")
            self.out += self.mem[addr:addr + n]
        elif op == 5 and len(data) == 2:
            self.mem[:] = b"\xff" * CARD_SIZE
            self.erased += 1
            self.out += b"\x00\x00\x01"
        elif op == 4 and len(data) == 8:
            self.pending = (int.from_bytes(data[4:8], "big"), (data[2] << 8) | data[3])
            self.out += b"\x01"
        else:
            raise AssertionError(f"unexpected command {data.hex()}")

    def read(self, n, timeout=5000):
        if not self.out:
            raise Timeout()
        chunk = bytes(self.out[:n])
        del self.out[:n]
        return chunk

    def drain(self):
        self.out.clear()


# ---------------------------------------------------------------- protocol
def status(box):
    box.drain()
    box.write(b"\x01")
    return box.read(64, timeout=3000)[0]


def read_card(box, slot_mask, addr=0, length=CARD_SIZE, progress=None):
    out = bytearray()
    while length > 0:
        n = min(length, READ_MAX)
        box.drain()
        box.write(header(0x02, slot_mask, n, addr))
        got = b""
        while len(got) < n:
            got += box.read(n - len(got), timeout=5000)
        out += got
        addr += n
        length -= n
        if progress:
            progress(len(out))
    return bytes(out)


def erase(box, slot_mask, timeout_s=90):
    box.drain()
    box.write(bytes([0x05 | MODE, slot_mask]))
    time.sleep(1.0)
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            b = box.read(1, timeout=1000)
        except Timeout:
            continue
        if b[0] != 0:
            return b[0]
    raise SystemExit("erase did not finish in time")


def write_chunk(box, slot_mask, addr, data):
    box.write(header(0x04 | MODE, slot_mask, len(data), addr))
    box.read(1, timeout=5000)  # ack
    box.write(data, timeout=10000)
    return box.read(1, timeout=10000)[0] != 0xFF


# ---------------------------------------------------------------- commands
def load_image(path, force):
    img = open(path, "rb").read()
    if len(img) > CARD_SIZE:
        raise SystemExit(f"image is {len(img)} bytes; the card holds {CARD_SIZE}")
    if not force and img[0xD0:0xDF] != b"Brother Project":
        raise SystemExit("image does not start with the expected card header (use --force to override)")
    return img.ljust(CARD_SIZE, b"\xff")


def diff_report(expected, actual):
    bad = [i for i in range(0, CARD_SIZE, CHUNK) if expected[i:i + CHUNK] != actual[i:i + CHUNK]]
    return bad


def pct(label):
    def f(done):
        sys.stdout.write(f"\r{label}: {done * 100 // CARD_SIZE}%")
        sys.stdout.flush()
    return f


def cmd_verify(box, a):
    slot = 1 << (a.slot - 1)
    img = load_image(a.image, a.force)
    card = read_card(box, slot, progress=pct("reading"))
    print()
    bad = diff_report(img, card)
    print("card matches image" if not bad else f"{len(bad)} differing 512-byte blocks, first at {bad[0]:#x}")
    return 0 if not bad else 1


def cmd_write(box, a):
    slot = 1 << (a.slot - 1)
    img = load_image(a.image, a.force)
    st = status(box)
    print(f"status {st:#04x}")
    if st & slot:
        raise SystemExit(f"slot {a.slot} reports empty - insert the card first")
    backup = read_card(box, slot, progress=pct("backing up card"))
    print()
    name = os.path.join(a.backup_dir, "card_backup_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".bin")
    open(name, "wb").write(backup)
    print(f"backup saved: {name}")
    todo = [i for i in range(0, CARD_SIZE, CHUNK) if img[i:i + CHUNK] != b"\xff" * CHUNK]
    print(f"plan: erase the card, then write {len(todo)} chunks of {CHUNK} bytes "
          f"({len(todo) * CHUNK // 1024} KB), then read back and compare")
    if not a.execute:
        print("dry run only - add --execute to do it")
        return 0
    if not a.yes and input("This ERASES the card. Type ERASE to continue: ").strip() != "ERASE":
        raise SystemExit("aborted")
    print(f"erase reply byte: {erase(box, slot):#04x}")
    for n, addr in enumerate(todo, 1):
        if not write_chunk(box, slot, addr, img[addr:addr + CHUNK]):
            raise SystemExit(f"\nwrite FAILED at {addr:#x}. Card is partly written. Restore with:\n"
                             f"  python3 abox_write.py write --image {name} --execute")
        if n % 16 == 0 or n == len(todo):
            sys.stdout.write(f"\rwriting: {n}/{len(todo)}")
            sys.stdout.flush()
    print()
    card = read_card(box, slot, progress=pct("verifying"))
    print()
    bad = diff_report(img, card)
    if bad:
        print(f"VERIFY FAILED: {len(bad)} differing blocks, first at {bad[0]:#x}. "
              f"Restore with: python3 abox_write.py write --image {name} --execute")
        return 1
    print("verified: card now matches the image exactly")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["verify", "write", "diagnose"])
    ap.add_argument("--image")
    ap.add_argument("--slot", type=int, default=1, choices=[1, 2, 3, 4])
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--yes", action="store_true", help="skip the typed confirmation")
    ap.add_argument("--force", action="store_true", help="skip the header sanity check")
    ap.add_argument("--backup-dir", default=".")
    ap.add_argument("--simulate", metavar="CARD_FILE", help="use a software model of the box holding this card image")
    a = ap.parse_args()
    if a.command == "diagnose":
        print(diagnose())
        return
    if not a.image:
        ap.error("--image is required")
    box = SimBox(open(a.simulate, "rb").read()) if a.simulate else UsbBox()
    sys.exit((cmd_verify if a.command == "verify" else cmd_write)(box, a))


if __name__ == "__main__":
    main()
