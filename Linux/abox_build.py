#!/usr/bin/env python3
"""Build a complete 512 KB Amazing Box (Brother/Baby Lock-type) card image from embroidery designs.

The layout was reverse-engineered from the vendor program (amazingboxii.exe, builder at 0x40e110) and is
checked byte for byte against a real card: rebuilding the four designs of the test card reproduces the card.

Input designs are the CSV files written by abox_decode.py (columns x,y,jump,trim,color_block; 0.1 mm units),
or any code that produces the same stitch list.

Usage:
  python3 abox_build.py --self-test card_full.bin          rebuild the card from its own decoded designs
  python3 abox_build.py -o new_card.bin design1.csv design2.csv ...   [--threads 13,2,56:20,2,14 ...]
Then write it with abox_write.py (it always makes a backup first).
"""
import argparse
import base64
import csv
import sys
import zlib

import abox_pec

CARD_SIZE = 0x80000
THUMB = 228  # 48 x 38 pixels, 1 bit per pixel, 6 bytes per row, least significant bit first
BASE = 0x400000
STATIC_B64 = (
    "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"
)


_STATIC = zlib.decompress(base64.b64decode("".join(STATIC_B64)))
HEADER_TEMPLATE = _STATIC[:0x1000]
CONST_617 = _STATIC[0x1000:0x1000 + 617]   # constant block at card offset 0x401b
FIXED_6000 = _STATIC[0x1000 + 617:]        # card bytes 0x6000 .. 0x15400, identical on every card
DEFAULT_THREADS = [0x0D, 0x02, 0x38, 0x05, 0x15, 0x14, 0x16, 0x1D]  # only a default palette order


class W:
    """Little writer that mimics the vendor's sequential file writes."""

    def __init__(self):
        self.b = bytearray()

    def v(self, value, size=3):
        self.b += (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")

    def raw(self, data):
        self.b += data

    def fill(self, byte, count):
        self.b += bytes([byte]) * count

    def __len__(self):
        return len(self.b)


def _prefix(colours):
    out, acc = [], 0
    for c in colours:
        out.append(acc)
        acc += c
    return out


# Vendor routine 0x40e5d0 (card bytes 0x1000 .. 0x3fff). Each op is (kind, size-or-fill, (c0, cn, cC)); the value
# or length is c0 + cn*n + cC*C with n = number of designs and C = total colour blocks. Fitted to the vendor code and
# checked against it for many (n, C) combinations. "colours-1" marks the one buffer that holds per-design data.
OPS_1000 = [
    ("v", 3, (4281344, 231, 231)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)),
    ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 1, 0)), ("v", 3, (4198506, 1, 0)), ("v", 3, (4198507, 1, 0)),
    ("v", 3, (4198508, 1, 0)), ("v", 3, (4198509, 1, 0)), ("v", 3, (4198510, 1, 0)), ("v", 3, (4198511, 1, 0)),
    ("v", 3, (4198512, 1, 0)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)),
    ("v", 3, (4198505, 0, 0)), ("v", 3, (4198513, 1, 0)), ("v", 3, (4198514, 1, 0)), ("v", 3, (4198505, 0, 0)),
    ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198516, 2, 0)), ("v", 3, (4198516, 3, 0)),
    ("v", 3, (4198515, 2, 0)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198517, 4, 0)),
    ("v", 3, (4198517, 5, 0)), ("v", 3, (4198516, 4, 0)), ("v", 3, (4198515, 1, 0)), ("v", 3, (4198505, 0, 0)),
    ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)), ("v", 3, (4198505, 0, 0)),
    ("b", 0, (0, 1, 0)), ("v", 4, (1738539016, 0, 0)), ("v", 4, (4294902016, 0, 0)), ("b", 0, (0, 1, 0)),
    ("v", 3, (393216, 0, 0)), ("b", 50, (0, 1, 0)), ("b", "colours-1", (0, 1, 0)), ("v", 1, (0, 0, 0)),
    ("b", 64, (0, 1, 0)), ("b", 6, (0, 1, 0)), ("b", 255, (12171, -6, 0)),
]


def header(n, C):
    """Bytes 0x000 .. 0xfff: fixed text plus three pointers that depend on the design / colour counts."""
    h = bytearray(HEADER_TEMPLATE)
    e = -(-n // 5)
    s = 3 * (16 * e + n)
    for pos, base in ((0x157, 0x40430F), (0x165, 0x40431B), (0x187, 0x404315)):
        h[pos:pos + 3] = (base + s + C).to_bytes(3, "little")
    return bytes(h)


def table_1000(n, C, colours):
    w = W()
    for kind, a, (c0, cn, cC) in OPS_1000:
        val = c0 + cn * n + cC * C
        if kind == "v":
            w.v(val, a)
        elif a == "colours-1":
            w.raw(bytes(c - 1 for c in colours))
        else:
            w.fill(a, val)
    assert len(w) == 0x3000, len(w)
    return bytes(w.b)


def table_4000(n, C, colours, threads):
    """Bytes 0x4000 .. 0x5fff (vendor routines 0x40eab0 and 0x40f140)."""
    A = 0x404045
    e = -(-n // 5)
    pre = _prefix(colours)
    w = W()
    for v in (0x404284, A, A, A, 0x4041A4, A, A, 0x40404C, C + n + 0x4042AD):
        w.v(v)
    w.raw(CONST_617)
    w.v(3 * n + C + 0x4042E5)
    for _ in range(3):
        w.v(0)
    for v in (0x4042A2, 0x4042A5, C + 0x4042A5, C + 0x4042A8, C + 0x4042AB, n + C + 0x4042AB, 231 * n + 0x415400):
        w.v(v)
    w.fill(0, C)
    w.v(0x2606)
    w.v(0x415400)
    w.fill(0, n)
    w.v(0x2606, 2)
    for v in (A, C + n + 0x4042B3, C + n + 0x4042B9, C + n + 0x4042BB):
        w.v(v)
    w.v(0, 2)
    for p in pre:
        w.v(p, 2)
    w.v(0x3BC00000, 4)
    w.v(0xFEFEFEFE, 4)
    w.v(0xFEFED7D7, 4)
    w.v(0x28D2, 2)
    w.fill(0xFF, 20)
    w.v(0, 4)
    w.v(0x0C001EB0, 4)
    w.fill(0, 42)
    var = 3 * (n + e) + C + 0x40430F
    for _ in range(e):
        w.v(var)
        var += 0x2D
    for k in range(e):
        esi = n - 5 * k
        idx = esi - 1
        const = (0x0AAFF3FC, 0x0AABF0FC, 0x0AAAF03C, 0x0AAAB00C)[idx] if 0 <= idx <= 3 else 0x0AAAA000
        w.v(const, 4)
        w.v(0xFEFEFEFE, 4)
        w.v(0x7777D1D1, 4)
        w.v(0x7878, 4)
        for t in (1, 2, 3, 4):
            w.v(t * 0x101 if esi > t else 0xFFFF, 2)
        w.v(0, 2)
        for t in (1, 2, 3, 4):
            w.v(t * 0x101 if esi > t else 0xFFFF, 2)
        w.v(5 * k, 2)
        w.v(5 * k, 2)
        w.v(((e + 0xF) << 4) & 0xFF, 1)
        w.v(0x1E, 1)
        w.v(0x0C00, 2)
        w.v(3 * n + C + 0x4042BB)
    w.v(n, 4)
    w.v(0, 2)
    w.v(n, 4)
    w.v(0, 2)
    w.v(A)
    w.v(3 * (16 * e + n) + C + 0x404326)
    w.v(5 * n + 48 * e + C + 0x404326)
    w.v(0, 2)
    for p in pre:
        w.v(p, 2)
    for t in threads:
        w.raw(bytes(t))
    if len(w) > 0x2000:
        raise ValueError("too many designs/colours for the card tables")
    w.fill(0xFF, 0x2000 - len(w))
    return bytes(w.b)


# ---------------------------------------------------------------- designs
class Design:
    """One design: stitches [(x, y, jump, trim)] in 0.1 mm, colour-change marks {stitch_index: 1|2},
    thread colour indexes (one per colour block) and optional 48x38 thumbnails."""

    def __init__(self, stitches, cc_marks, threads=None, overview=None, block_thumbs=None):
        self.stitches = stitches
        self.cc = dict(cc_marks)
        self.nblocks = len(self.cc) + 1
        self.threads = list(threads) if threads else [DEFAULT_THREADS[i % len(DEFAULT_THREADS)]
                                                      for i in range(self.nblocks)]
        if len(self.threads) != self.nblocks:
            raise ValueError(f"design has {self.nblocks} colour blocks but {len(self.threads)} thread colours given")
        self.overview = overview
        self.block_thumbs = block_thumbs

    def sewn(self):
        return [(x, y) for (x, y, j, t) in self.stitches if not (j or t)]

    def size(self):
        pts = [(x, y) for (x, y, j, t) in self.stitches[1:] if not (j or t)] or self.sewn() or [(0, 0)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return max(xs) - min(xs), max(ys) - min(ys)

    def block_ranges(self):
        marks = sorted(self.cc)
        bounds = [0] + marks + [len(self.stitches)]
        return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]

    def block(self):
        w, h = self.size()
        return abox_pec.encode_block(w, h, self.stitches, self.cc)


def build_image(designs):
    n = len(designs)
    if not 1 <= n <= 12:
        raise ValueError("1 to 12 designs per card")
    colours = [d.nblocks for d in designs]
    C = sum(colours)
    threads = [d.threads for d in designs]
    img = bytearray()
    img += header(n, C)
    img += table_1000(n, C, colours)
    img += table_4000(n, C, colours, threads)
    img += FIXED_6000
    assert len(img) == 0x15400, hex(len(img))
    w = W()
    ptr = 0x415400 + 3 * n
    for _ in designs:
        w.v(ptr)
        ptr += THUMB
    thumbs = [d.overview or render_thumb(d) for d in designs]
    for t in thumbs:
        w.raw(t)
    ptr = 0x415400 + 3 * C + 231 * n
    for _ in range(C):
        w.v(ptr)
        ptr += THUMB
    for d in designs:
        bt = d.block_thumbs or render_block_thumbs(d)
        for t in bt:
            w.raw(t)
    img += w.b
    blocks = [d.block() for d in designs]
    ptr = BASE + len(img) + 3 * n
    for blk in blocks:
        img += ptr.to_bytes(3, "little")
        ptr += len(blk)
    for blk in blocks:
        img += blk
    if len(img) > CARD_SIZE:
        raise ValueError(f"designs need {len(img)} bytes; the card holds {CARD_SIZE}")
    return bytes(img).ljust(CARD_SIZE, b"\xff")


# ---------------------------------------------------------------- thumbnails
# Preview bitmaps shown on the machine's screen: 48x38 pixels, a rounded frame, the design scaled into the frame.
# The frame is exact (copied from the vendor's output); the stitch drawing is an approximation of the vendor's
# renderer (about 85% of pixels agree on the test card), which only affects the small preview picture.
def _frame():
    px = set()
    for x in range(4, 44):
        px.add((1, x))
        px.add((36, x))
    for r, (a, b) in {2: (3, 44), 3: (2, 45), 34: (2, 45), 35: (3, 44)}.items():
        px.add((r, a))
        px.add((r, b))
    for r in range(4, 34):
        px.add((r, 1))
        px.add((r, 46))
    return px


def _line(p, q):
    (x0, y0), (x1, y1) = p, q
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err, out = dx + dy, []
    while True:
        out.append((y0, x0))
        if x0 == x1 and y0 == y1:
            return out
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def _pack(pixels):
    out = bytearray(THUMB)
    for (r, x) in pixels:
        if 0 <= r < 38 and 0 <= x < 48:
            out[6 * r + x // 8] |= 1 << (x % 8)
    return bytes(out)


def _transform(design):
    sew = design.sewn()
    if not sew:
        return lambda x, y: (24, 19)
    minx, maxx = min(p[0] for p in sew), max(p[0] for p in sew)
    miny, maxy = min(p[1] for p in sew), max(p[1] for p in sew)
    W, H = 38, 32
    d = max((maxx - minx) / W, (maxy - miny) / H, 1e-9)
    ox, oy = 4 + (W - (maxx - minx) / d) / 2, 4 + (H - (maxy - miny) / d) / 2
    return lambda x, y: (int((ox + (x - minx) / d) // 1), int((oy + (y - miny) / d) // 1))


def _draw(stitches, tf):
    px, prev = set(), None
    for (x, y, j, t) in stitches:
        p = tf(x, y)
        if not (j or t) and prev is not None:
            px.update(_line(prev, p))
        prev = p
    return px


def render_thumb(design):
    return _pack(_frame() | _draw(design.stitches, _transform(design)))


def render_block_thumbs(design):
    tf = _transform(design)
    return [_pack(_frame() | _draw(design.stitches[a:b], tf)) for a, b in design.block_ranges()]


def load_csv(path):
    st, cc, last = [], {}, 0
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            blk = int(row["color_block"])
            if blk != last:
                cc[len(st)] = 1 if len(cc) % 2 == 0 else 2
                last = blk
            st.append((int(row["x"]), int(row["y"]), bool(int(row["jump"])), bool(int(row["trim"]))))
    return st, cc


def parse_threads(text, count):
    vals = [int(x, 0) for x in text.split(",")]
    if len(vals) != count:
        raise SystemExit(f"--threads needs {count} values for this design, got {len(vals)}")
    return vals


def self_test(path):
    """Decode the designs of a real card, rebuild the card from them, compare byte for byte."""
    card = open(path, "rb").read().ljust(CARD_SIZE, b"\xff")
    blocks = list(abox_pec.find_blocks(card))
    n = len(blocks)
    C = sum(len(cc) + 1 for *_, cc, _e in blocks)
    # thread indexes and thumbnails come from the card itself for the exact comparison
    colours = [len(cc) + 1 for (_i, _w, _h, _st, cc, _e) in blocks]
    tpos = 0x4000 + (card[0x4000:0x6000].find(b"") if False else 0)
    # the thread list sits right after the second prefix table; locate it by rebuilding the tables
    ref_tables = table_4000(n, C, colours, [bytes(c) for c in colours])
    thr_off = None
    for k in range(0x2000 - sum(colours)):
        if ref_tables[k:k + sum(colours)] == bytes(sum(colours)):
            thr_off = 0x4000 + k
    threads, p = [], thr_off
    for c in colours:
        threads.append(list(card[p:p + c]))
        p += c
    base = 0x15400 + 3 * n
    ovs = [card[base + THUMB * i:base + THUMB * (i + 1)] for i in range(n)]
    p = 0x15400 + 231 * n + 3 * C
    designs, k = [], 0
    for (i, (_o, w, h, st, cc, e)), th, ov in zip(enumerate(blocks), threads, ovs):
        bt = [card[p + THUMB * j:p + THUMB * (j + 1)] for j in range(len(cc) + 1)]
        p += THUMB * (len(cc) + 1)
        designs.append(Design(st, cc, th, ov, bt))
    img = build_image(designs)
    same = img == card
    print(f"{n} designs, {C} colour blocks: rebuilt image is {'IDENTICAL to' if same else 'DIFFERENT from'} the card")
    if not same:
        bad = [i for i in range(CARD_SIZE) if img[i] != card[i]]
        print(f"{len(bad)} differing bytes, first at {bad[0]:#x}")
    # preview renderer agreement (informational): overlap / union of the drawn pixels, frame excluded
    inter = union = 0
    fr = _pack(_frame())
    for d, ov in zip(designs, ovs):
        mine = render_thumb(d)
        for x, y, f in zip(mine, ov, fr):
            inter += bin(x & y & ~f & 0xFF).count("1")
            union += bin((x | y) & ~f & 0xFF).count("1")
    print(f"generated overview previews: {inter * 100 // max(union, 1)}% pixel overlap with the vendor's")
    return 0 if same else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="*", help="design CSV files (from abox_decode.py), up to 12")
    ap.add_argument("-o", "--output", default="new_card.bin")
    ap.add_argument("--threads", action="append", metavar="LIST",
                    help="thread colour indexes for the next CSV, comma separated (one per colour block); repeat per design")
    ap.add_argument("--self-test", metavar="CARD_DUMP", help="rebuild a real card dump from its own designs and compare")
    a = ap.parse_args()
    if a.self_test:
        sys.exit(self_test(a.self_test))
    if not a.csv:
        ap.error("give at least one design CSV, or --self-test")
    designs = []
    for i, path in enumerate(a.csv):
        st, cc = load_csv(path)
        th = parse_threads(a.threads[i], len(cc) + 1) if a.threads and i < len(a.threads) else None
        designs.append(Design(st, cc, th))
    img = build_image(designs)
    open(a.output, "wb").write(img)
    used = max(i for i in range(CARD_SIZE) if img[i] != 0xFF) + 1
    print(f"wrote {a.output}: {len(designs)} design(s), {used} of {CARD_SIZE} bytes used")
    print("write it to the card with:  python3 abox_write.py write --image", a.output, "--execute")


if __name__ == "__main__":
    main()
