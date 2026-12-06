#!/usr/bin/env python3
"""Decode embroidery designs from an Amazing Box / Brother-style card dump.

Format notes (worked out from one card, see "Amazing Box 2 protocol notes.md"):
  * each design is a PEC-style stitch stream: 7-bit signed deltas, 12-bit long
    deltas when the high bit is set (0x20 = trim, 0x10 = jump), "FE B0 xx" =
    colour change, 0xFF = end of design.
  * on the card every stream is preceded by 4 zero bytes and starts with an F0 token.
Units are 0.1 mm. Pure standard library; writes one SVG and one CSV per design.

Usage:  python3 abox_decode.py card_full.bin outdir
"""
import os
import sys

PALETTE = ["#d62728", "#1f77b4", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f"]


def decode(d, s):
    """Return (stitches, colour_change_indexes, end_pos) or None if the stream is invalid."""
    i, x, y, n = s, 0, 0, len(d)
    st, cc = [], []

    def axis(i):
        a = d[i]
        if a & 0x80:
            v = ((a << 8) | d[i + 1]) & 0xFFF
            return (v - 0x1000 if v >= 0x800 else v), i + 2, bool(a & 0x20), bool(a & 0x10)
        return (a - 0x80 if a >= 0x40 else a), i + 1, False, False

    while i < n - 2:
        if d[i] == 0xFF:
            return st, cc, i
        if d[i] == 0xFE and d[i + 1] == 0xB0:
            cc.append(len(st))
            i += 3
            continue
        dx, i, t1, j1 = axis(i)
        if d[i] == 0xFF:
            return None
        dy, i, t2, j2 = axis(i)
        x += dx
        y += dy
        st.append((x, y, j1 or j2, t1 or t2))
    return None


def find_designs(d):
    """A design block is: 00 00 00 00 F0 <width u16> <height u16> E0 01 B0 01, then the stitch stream.
    Width/height are in 0.1 mm and match the stitch bounding box exactly."""
    out, pos = [], 0
    while True:
        i = d.find(b"\x00\x00\x00\x00\xf0", pos)
        if i == -1:
            return out
        r = decode(d, i + 13) if d[i + 9:i + 13] == b"\xe0\x01\xb0\x01" else None
        if r and len(r[0]) >= 100:
            w = d[i + 5] | (d[i + 6] << 8)
            h = d[i + 7] | (d[i + 8] << 8)
            out.append((i, r, (w, h)))
            pos = r[2] + 1
        else:
            pos = i + 1


def to_svg(st, cc):
    first = next((k for k, p in enumerate(st) if p[2] or p[3]), 0)
    sew = [p for p in st[first:] if not (p[2] or p[3])] or st  # skip origin and jumps
    xs = [p[0] for p in sew]
    ys = [p[1] for p in sew]
    w, h = max(xs) - min(xs) + 20, max(ys) - min(ys) + 20
    bounds = [0] + cc + [len(st)]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{min(xs)-10} {min(ys)-10} {w} {h}" '
             f'width="{w/2:.0f}" height="{h/2:.0f}" style="background:#fff">']
    for n in range(len(bounds) - 1):
        pts = []
        paths = []
        for (x, y, j, t) in st[bounds[n]:bounds[n + 1]]:
            if j or t:
                if len(pts) > 1:
                    paths.append(pts)
                pts = [(x, y)]
            else:
                pts.append((x, y))
        if len(pts) > 1:
            paths.append(pts)
        for p in paths:
            parts.append(f'<polyline fill="none" stroke="{PALETTE[n % 8]}" stroke-width="2" points="'
                         + " ".join(f"{a},{b}" for a, b in p) + '"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    d = open(sys.argv[1], "rb").read()
    os.makedirs(sys.argv[2], exist_ok=True)
    designs = find_designs(d)
    print(f"{len(designs)} design(s) found")
    for k, (start, (st, cc, end), (w, h)) in enumerate(designs, 1):
        print(f"design {k}: offset {start:#x}-{end:#x}, {len(st)} stitches, {len(cc) + 1} colour block(s), "
              f"size {w / 10:.1f} x {h / 10:.1f} mm")
        base = os.path.join(sys.argv[2], f"design{k}")
        open(base + ".svg", "w").write(to_svg(st, cc))
        with open(base + ".csv", "w") as f:
            f.write("x,y,jump,trim,color_block\n")
            block = 0
            nxt = cc[0] if cc else None
            ci = 0
            for idx, (x, y, j, t) in enumerate(st):
                while nxt is not None and idx >= nxt:
                    block += 1
                    ci += 1
                    nxt = cc[ci] if ci < len(cc) else None
                f.write(f"{x},{y},{int(j)},{int(t)},{block}\n")


if __name__ == "__main__":
    main()
