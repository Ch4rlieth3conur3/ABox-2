#!/usr/bin/env python3
"""PEC-style stitch block encoder/decoder used on Amazing Box / Brother cards, plus a round-trip self-test.

Block layout on the card:  00 00 00 00 F0 <w u16> <h u16> E0 01 B0 01 <stream> FF
Stream tokens (per stitch, two axes dx then dy):
  short  : 1 byte, 7-bit signed (-64..63), used only when no jump/trim flag
  long   : 2 bytes, 0x8000 | 0x2000 (trim) | 0x1000 (jump) | 12-bit signed value (flags on both axes)
  colour : FE B0 xx   (xx alternates 1 and 2 in the card examples)
Units 0.1 mm. Verified byte-for-byte on the 4 designs of one card.

Usage: python3 abox_pec.py card_full.bin     (re-encodes every design and compares with the card)
"""
import sys

HEAD = b"\x00\x00\x00\x00\xf0"
TAIL = b"\xe0\x01\xb0\x01"


def decode_stream(d, i):
    """-> (stitches [(x,y,jump,trim)], colour_marks {stitch_index: value}, index of the FF terminator)"""
    x = y = 0
    st, cc = [], {}
    while True:
        if d[i] == 0xFF:
            return st, cc, i
        if d[i] == 0xFE and d[i + 1] == 0xB0:
            cc[len(st)] = d[i + 2]
            i += 3
            continue
        j = t = False
        v2 = []
        for _ in range(2):
            a = d[i]
            if a & 0x80:
                v = ((a << 8) | d[i + 1]) & 0xFFF
                v = v - 0x1000 if v >= 0x800 else v
                t |= bool(a & 0x20)
                j |= bool(a & 0x10)
                i += 2
            else:
                v = a - 0x80 if a >= 0x40 else a
                i += 1
            v2.append(v)
        x += v2[0]
        y += v2[1]
        st.append((x, y, j, t))


def encode_stream(stitches, cc_marks):
    out = bytearray()
    px = py = 0
    for k, (x, y, j, t) in enumerate(stitches):
        if k in cc_marks:
            out += bytes([0xFE, 0xB0, cc_marks[k]])
        dx, dy, px, py = x - px, y - py, x, y
        flag = (0x2000 if t else 0) | (0x1000 if j else 0)
        for v in (dx, dy):
            if flag or not -64 <= v <= 63:
                w = 0x8000 | flag | (v & 0xFFF)
                out += bytes([w >> 8, w & 0xFF])
            else:
                out.append(v & 0x7F)
    if len(stitches) in cc_marks:
        out += bytes([0xFE, 0xB0, cc_marks[len(stitches)]])
    out.append(0xFF)
    return bytes(out)


def encode_block(w, h, stitches, cc_marks):
    return HEAD + w.to_bytes(2, "little") + h.to_bytes(2, "little") + TAIL + encode_stream(stitches, cc_marks)


def find_blocks(d):
    pos = 0
    while True:
        i = d.find(HEAD, pos)
        if i == -1:
            return
        if d[i + 9:i + 13] == TAIL:
            try:
                st, cc, end = decode_stream(d, i + 13)
            except IndexError:
                st = []
            if len(st) >= 100:
                yield i, int.from_bytes(d[i + 5:i + 7], "little"), int.from_bytes(d[i + 7:i + 9], "little"), st, cc, end
                pos = end + 1
                continue
        pos = i + 1


if __name__ == "__main__":
    d = open(sys.argv[1], "rb").read()
    ok = True
    for n, (i, w, h, st, cc, end) in enumerate(find_blocks(d), 1):
        same = encode_block(w, h, st, cc) == d[i:end + 1]
        ok &= same
        print(f"design {n}: {len(st)} stitches, {w / 10:.1f} x {h / 10:.1f} mm, re-encode {'IDENTICAL' if same else 'DIFFERENT'}")
    sys.exit(0 if ok else 1)
