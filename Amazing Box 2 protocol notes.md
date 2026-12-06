# Amazing Box 2 (USB 0dc0:0012) protocol notes

Source: static analysis of `amazingboxii.exe` from `AmazingBoxII_4611.exe` (v4.6.1.1). No hardware was driven beyond the status byte; everything marked *inferred* is read from code, not verified on a box.

## Transport
- The installer contains no driver (`.sys`/`.inf`). Files: `amazingboxii.exe`, `ClrEdit.exe`, MFC42/MSVC runtime DLLs, `sockets.ini` (card list), `hoops.txt`, `ThreadDensity.txt`, `converter.pdf`.
- The program opens `\\.\ECnvtBx0`, falling back to `\\.\MagicBx0`, with plain `CreateFileA`, then talks only with `ReadFile`/`WriteFile`. It imports no `DeviceIoControl`. So the missing Windows driver is most likely a transparent bridge: `WriteFile` goes to bulk OUT 0x02 and `ReadFile` comes from bulk IN 0x81 (*inferred*). That is why plain pyusb on those two endpoints is enough on Linux.
- Multi-byte fields are big-endian.

## Command header
`[cmd, slotmask, len_hi, len_lo, addr3, addr2, addr1, addr0]`
- `slotmask` is one-hot, 1/2/4/8 (the vendor code uses exactly those values; they match the 4 low bits of the status byte). *inferred*
- Bit 7 of `cmd` selects a "slow" variant with delays (0x82 / 0x84 / 0x85). The vendor code mostly uses the fast form (bit 7 clear).
- A global mode byte (0x00 or 0x40) is OR-ed into the 0x01, 0x04 and 0x05 commands.

## Commands
| cmd | what the code does | confidence |
|---|---|---|
| 0x01 | Send 1 byte, read 1 byte: status. Low 4 bits, one per slot, 1 = empty. Observed `0f` empty, `0e` card in slot 1. | verified |
| 0x02 | READ. Send 8-byte header, read `len` bytes (<= 0x1000 per request). | decoded from code, not yet run |
| 0x04 | WRITE. Send header, read 1 byte (ready), send data (<= 0x200 per chunk), read 1 byte status; 0xff = failure. | decoded, **writes to card** |
| 0x05 | Send `[cmd, arg]`, wait 1 s (6 s slow), poll one byte until nonzero. Called right before the write loop. Likely erase or prepare. | purpose unknown, **treat as destructive** |
| 0x20, 0x22, 0x23, 0x24, 0x26, 0x27, 0x29 | A second command family that looks like raw flash operations: 0x27 returns a 2-byte reply (looks like a chip ID), 0x26 looks like erase, 0x23 + 0x24 look like load buffer + program, with a status poll on bit 0x40. | guesses, **erase/program risk** |

## Card image layout (from one 512 KB dump of an Amazing Box card)
- Offsets `0x00`-`0xff`: Great Notions copyright (129 bytes, space padded), then `Brother Project` / `Version 1.0.1` / `1997/9/23 Build` / `brother_sewing` (the header strings also sit in `amazingboxii.exe` near file offset `0x84470`, and the writer function is at `0x40e240`).
- Pointers are 3-byte little-endian with the card mapped at `0x400000` (a value `0x416531` means card offset `0x16531`). Some header fields are 4-byte little-endian (`5c 20 01 40` = `0x4001205c`).
- A table at `0x1000` points at a record (here at `0x16525`) holding one pointer per design. Designs are stored as PEC-style stitch streams after thumbnails and tables: 7-bit deltas, 12-bit long deltas (`0x20` trim, `0x10` jump), `FE B0 xx` colour change, `FF` end. Each stream is preceded by 4 zero bytes and an `F0` token.
- This card holds 4 designs (balloons and streamers, "0", "1", "Celebrating"), about 108 KB used. Decoded with `abox_decode.py`; the picture check was visual only.
- Exact block layout (verified): `00 00 00 00 F0 <width u16> <height u16> E0 01 B0 01`, then the stitch stream, then `FF`. Width/height are in 0.1 mm and equal the stitch bounding box exactly. Stitches start 13 bytes after the zeros. `abox_pec.py` re-encodes all four designs byte for byte (short token only for -64..63 with no flag, otherwise a 2-byte long token with the 0x2000 trim / 0x1000 jump flag on both axes; colour change `FE B0 xx`, xx alternating 1 and 2).
- Full image map (verified: `abox_build.py --self-test` rebuilds the test card byte for byte; tables also cross-checked against the vendor code run in an x86 interpreter for many design/colour counts). n = designs, C = total colour blocks, e = ceil(n/5):
  - `0x0000-0x0fff` fixed header text; only three 3-byte pointers (at 0x157, 0x165, 0x187) change: `0x40430f/0x40431b/0x404315 + 3*(16e+n) + C`.
  - `0x1000-0x3fff` pointer tables, every value a linear function of n and C (first one `0x415400 + 231*(n+C)`).
  - `0x4000-0x5fff` more tables, then the per-design thread colour indexes (PEC palette numbers, one byte per colour block) just before the 0xFF padding; the table size grows with n and C.
  - `0x6000-0x153ff` identical on every card (tile/pointer tables and 0xd3b9 bytes of constant preview data).
  - `0x15400`: n pointers, n overview thumbnails, C pointers, C colour-block thumbnails. A thumbnail is 228 bytes: 48x38 bits, 6 bytes per row, least significant bit first, with a rounded frame. Then n design pointers (3 bytes, `0x400000 + offset`) followed by the design blocks back to back; the rest of the 512 KB is 0xFF.
  - Thumbnail drawing is only approximated by the builder (frame exact, about 80% of stitch pixels match the vendor's). That only changes the little preview picture.

## Write path (decoded from the vendor code, NOT yet tried on hardware)
Vendor routine `WriteCard(slot, size)` at `0x408730`, called with slot 1 and size `0x80000` for Brother/Baby Lock cards, with the mode byte 0x40 set first (`0x41e650`) and the "fast" flag set. It builds the whole image in memory, then:
1. Erase: send `[0x05|0x40, slot]`, wait 1 s, poll one byte until it is non-zero (the vendor routine at `0x41e580`).
2. For each 512-byte chunk of the image that is not all `0xFF`: send `[0x04|0x40, slot, len_hi, len_lo, addr(4 bytes BE)]`, read 1 ack byte, send the 512 data bytes, read 1 status byte; `0xFF` means failure (routine at `0x41e3a0`). Bit 7 of the opcode selects a slow variant that sleeps 10 ms / 100 ms between steps.
A second card family (Janome/Elna style, 528-byte pages with ECC, opcodes `0x22`-`0x27`) uses a different branch and is not covered. The vendor code never actually checks the write status it gets back, so `abox_write.py` verifies by reading the whole card back.

## Earlier blind probes
The single-byte sweeps and `probe3.py` sent 0x05, 0x20, 0x24 and 0x26 among others. A lone byte should be an incomplete command, but the box did answer 0x24/0x26 (`7f`), so I can't rule out an effect on a card that was in the slot. Don't re-run those scripts with a card that matters. Use `abox_read.py`, which sends only 0x01 and 0x02.
