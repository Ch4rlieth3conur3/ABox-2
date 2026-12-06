# Amazing Box 2 for Linux and Windows

Open-source tools for the **Amazing Box 2** embroidery card reader/writer (USB `0dc0:0012`, G7 Solutions / Great Notions) that work without the original Windows driver. Pick `.PES` designs in a small window and write them to a Brother-compatible card (Baby Lock, Bernina Deco, Brother, Simplicity, Viking 1+, Rose 605 type cards).

Everything here was reverse-engineered from the vendor's `amazingboxii.exe` and from a real card dump. It is **unofficial** and not affiliated with the maker of the box.

> **Warning:** writing replaces *everything* on the card. The app saves a full backup first, but use a card you can afford to experiment with until you trust the result on your machine.

## What works

| Feature | Status |
|---|---|
| Read the whole card (512 KB) | Verified on hardware |
| Erase and write, with read-back verification | Verified on hardware |
| Build a complete card image from `.PES` files | Verified: the layout rebuilds a real card byte for byte |
| Writing PES designs to a card and sewing them | Works on the author's machine (one setup); reports from other machines welcome |
| Linux (Mint 22 tested), Windows 10/11 | Linux tested; Windows code and installer **not yet tested** |
| Card family with 528-byte pages (Janome, Elna, ...) | Not supported |
| Slots 2 to 4 | Written to follow the vendor protocol, untested (the author only has a slot 1 card) |

## Install

### Linux (Mint / Ubuntu / Debian)

```sh
./install.sh                # installs python3-tk, python3-usb and a udev rule
# unplug and replug the box
python3 abox_gui.py
```

The udev rule is `SUBSYSTEM=="usb", ATTR{idVendor}=="0dc0", ATTR{idProduct}=="0012", MODE="0666"`. The box must not be attached to a virtual machine.

### Windows 10/11

**Installer:** push a tag like `v1.0.0` (or run the *Windows installer* workflow in GitHub Actions) and download `AmazingBox-Setup.exe` from the run artifacts / release. Or build it yourself on Windows with `installer\build_installer.bat` (needs Python and Inno Setup). The installer sets up the program and opens Zadig for the one-time driver step. Manual route:

The box has no Windows driver, so it needs the generic WinUSB driver once:

1. Install Python 3.9+ from python.org (tick *Add python.exe to PATH*).
2. Run `setup_windows.bat` (installs `pyusb` and `libusb-package`).
3. Plug in the box, open [Zadig](https://zadig.akeo.ie/), choose *Options > List All Devices*, select the device `0DC0 0012`, pick **WinUSB** and press *Install Driver*. Replug the box.
4. Run `run_abox.bat`.

Close the original Amazing Box software first, it holds the device. `build_exe.bat` optionally builds a single `AmazingBox.exe`.

## Use

1. Click **Add PES...** and choose up to 12 designs. The bar shows how much of the 512 KB card they use.
2. Reorder with **Move up / Move down**.
3. Click **Write to card**. The app backs up the card (to `~/AmazingBox-backups`), erases it, writes the designs and reads everything back to verify.

Other buttons: **Save image file...** (write the 512 KB card image to disk instead), **Back up card...**, **Restore backup...** (puts a saved image back on the card).

## Command-line tools

| Tool | Purpose |
|---|---|
| `abox_read.py` | Read-only: `status`, `read`, `dump --out card.bin` |
| `abox_decode.py` | Decode the designs on a card dump to SVG and CSV (x, y, jump, trim, colour block; 0.1 mm units) |
| `abox_build.py` | Build a card image from CSVs; `--self-test card.bin` rebuilds a real dump from its own designs and compares |
| `abox_write.py` | `verify` or `write` an image to the card (`--simulate` runs against a software model of the box) |
| `abox_pes.py`, `abox_pec.py` | PES reader and PEC stitch encoder/decoder used by the above |

Example:

```sh
python3 abox_read.py dump --slot 1 --size 524288 --out card_full.bin
python3 abox_decode.py card_full.bin out/          # SVG previews and CSV stitch lists
python3 abox_build.py --self-test card_full.bin    # should print IDENTICAL
python3 abox_write.py write --image new_card.bin   # dry run; add --execute to really write
```

## How it works (short version)

* **Transport:** vendor-specific USB interface with two bulk endpoints (OUT `0x02`, IN `0x81`). The vendor program uses only plain read/write calls, so a userspace USB library is enough.
* **Protocol:** 8-byte big-endian command header `[cmd, slot, len_hi, len_lo, addr(4)]`. `0x01` status, `0x02` read, `0x44` write (512-byte chunks), `0x45` erase.
* **Card:** a flat 512 KB flash image with no filesystem. Designs are PEC stitch streams plus 48x38 1-bit thumbnails, indexed by pointer tables whose values are fixed functions of the number of designs and colour blocks.
* **PES to card:** the PEC section of a PES file is stored on the card essentially unchanged, exactly as the vendor program does.

The full byte-level description is in [`Amazing Box 2 protocol notes.md`](Amazing%20Box%202%20protocol%20notes.md).

## Limitations and cautions

* No check that a design fits your machine's hoop.
* Thumbnails come from the PES file; thumbnails generated from CSV input are only an approximation (the vendor's drawing rule is unknown).
* The final section of the builder (thumbnails and design pointers) is verified on one real card (4 designs, 15 colour blocks); the tables before it were also checked against the vendor code for many other counts. If a card with other counts is rejected by your machine, please open an issue with a dump.
* Flash is erased as a whole; there is no way to add one design without rewriting the card (the app does this for you).
* Early blind probing during development sent some unknown single bytes (e.g. `0x05`, `0x24`, `0x26`) to the box. Do not run old probe scripts with a card you care about; use `abox_read.py`.

## Requirements

Python 3.9+, `pyusb` (and `libusb-package` on Windows), `tkinter` for the GUI. Nothing else.

## Contributing

Dumps of other cards (blank, other brands, 1 MB / 2 MB sizes), results on other machines, and Windows test reports are the most useful contributions. Open an issue and say what machine and card you used.

## Legal

The vendor program itself is not included, but `abox_build.py` embeds a small block of constant bytes that every card carries (the card header text, including the manufacturer's copyright notice, and fixed preview/table data), taken from a real card. Consider whether that suits the licence you choose. Interoperability research only; "Amazing Box", "Great Notions", "Brother", "Baby Lock" and other names belong to their owners. Provided as is, with no warranty: you use it at your own risk. Add a licence file of your choice (MIT is a common one) before publishing.
