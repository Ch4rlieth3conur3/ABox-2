#!/usr/bin/env python3
"""Read Brother .PES embroidery files and turn them into card designs for abox_build.

A PES file contains a PEC block (offset stored at byte 8). The card stores the PEC stitch stream and the
PEC thumbnails unchanged, which is exactly what the vendor program does, so no stitch conversion is needed.
"""
import abox_pec

THUMB = 228


class PesError(Exception):
    pass


class PesDesign:
    """Duck-types abox_build.Design for build_image()."""

    def __init__(self, name, nblocks, threads, stream, overview, block_thumbs, w, h, stitches):
        self.name, self.nblocks, self.threads = name, nblocks, threads
        self.stream, self.overview, self.block_thumbs = stream, overview, block_thumbs
        self.width, self.height, self.stitches = w, h, stitches

    def block(self):
        return b"\x00\x00\x00\x00" + self.stream


def load_pes(path):
    d = open(path, "rb").read()
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    if d[:4] != b"#PES":
        raise PesError(f"{name}: not a PES file (missing #PES header)")
    if len(d) < 16:
        raise PesError(f"{name}: file too short")
    pec = int.from_bytes(d[8:12], "little")
    if pec < 12 or pec + 0x210 > len(d):
        raise PesError(f"{name}: bad PEC offset")
    nblocks = d[pec + 0x30] + 1
    threads = list(d[pec + 0x31:pec + 0x31 + nblocks])
    base = pec + 0x202
    V = int.from_bytes(d[base:base + 3], "little")
    stream = d[base + 5:base + V - 2]
    thumbs_at = base + V - 2
    if V < 20 or thumbs_at + THUMB * (1 + nblocks) > len(d):
        raise PesError(f"{name}: truncated or unsupported PEC data")
    if stream[:1] != b"\xf0" or stream[-1:] != b"\xff" or stream[5:9] != b"\xe0\x01\xb0\x01":
        raise PesError(f"{name}: unexpected stitch data layout")
    w = int.from_bytes(stream[1:3], "little")
    h = int.from_bytes(stream[3:5], "little")
    try:
        st, cc, end = abox_pec.decode_stream(stream, 9)
    except IndexError:
        raise PesError(f"{name}: stitch data is damaged")
    if end != len(stream) - 1:
        raise PesError(f"{name}: stitch data has extra bytes")
    if len(cc) + 1 != nblocks:
        raise PesError(f"{name}: header says {nblocks} colours but the stitches have {len(cc) + 1}")
    thumbs = [d[thumbs_at + THUMB * i:thumbs_at + THUMB * (i + 1)] for i in range(1 + nblocks)]
    return PesDesign(name, nblocks, threads, stream, thumbs[0], thumbs[1:], w, h, st)


def write_pes(path, design, label="LA:design"):
    """Minimal PES writer (PEC section only) - used for testing and for exporting card designs."""
    stream = design.block()[4:]
    V = len(stream) + 7
    hdr = bytearray(0x200)
    hdr[:3] = b"LA:"
    hdr[3:19] = label[3:].ljust(16).encode()[:16]
    hdr[0x30] = design.nblocks - 1
    hdr[0x31:0x31 + design.nblocks] = bytes(design.threads)
    ov = design.overview
    bt = design.block_thumbs
    body = bytes(hdr) + b"\x00\x00" + V.to_bytes(3, "little") + b"\x31\xff" + stream + ov + b"".join(bt)
    open(path, "wb").write(b"#PES0001" + (12).to_bytes(4, "little") + body)
