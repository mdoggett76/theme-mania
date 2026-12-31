"""Reader/writer for CursorFX .CursorFX theme files (layout worked out from the
installed themes; see notes below).

File  = 184-byte header + zlib stream (stored raw when the size @0x78 is 0).
  header: u32 1, u32 184, u32 uncompressed_size, u32 2003,
          "Copyright ..." text at 0x10..0x50, u32 1 @0x68, u32 1 @0x74,
          u32 compressed_size @0x78; everything else 0 for a theme with no effects.
Body  = optional UTF-16 info strings (name, author, version, url, email, extra;
        lengths/ends in header 0x88..0xB7), then back-to-back cursor records, each:
  88-byte header (22 x u32, last 8 bytes are a float64 scale):
    [0] 2  [1] 88  [2] record size  [3] 3  [4] cursor id  [5] 1  [6] 0
    [7] frame count  [8] strip width (all frames side by side)  [9] height
    [10] frame delay ms  [11] 2 if animated else 0  [12] 0
    [13] hotspot x  [14] hotspot y (from top-left, per frame)
    [15] 88 (pixel offset)  [16] pixel bytes  [17] 88  [18..19] 0
    [20..21] float64 scale (1.0, 1.25, 1.5, 2.0 ...)
  then width*height BGRA pixels, rows bottom-up.
Cursor ids: 0 normal, 1 help, 2 working in background, 3 busy, 4 precision,
  5 text, 6 handwriting, 7 unavailable, 8/9 vertical resize, 10/11 horizontal
  resize, 12/13 NW-SE diagonal, 14/15 NE-SW diagonal, 16 move, 17 alternate,
  18 link.
"""
import struct
import zlib

from PIL import Image

COPYRIGHT = "Copyright \xa9 2007-2013 Stardock Corporation".encode("latin-1")


def read(path):
    b = open(path, "rb").read()
    hs = struct.unpack_from("<I", b, 4)[0]
    csize = struct.unpack_from("<I", b, 0x78)[0]
    body = zlib.decompress(b[hs:]) if csize else b[hs:]
    pairs = [struct.unpack_from("<2I", b, 0x88 + 8 * i) for i in range(6)]
    info = tuple(body[e - n:e].decode("utf-16le").rstrip("\0") for n, e in pairs)
    recs, o = [], pairs[-1][1]
    while o < len(body):
        h = struct.unpack_from("<22I", body, o)
        scale = struct.unpack_from("<d", body, o + 80)[0]
        w, hh = h[8], h[9]
        im = Image.frombytes("RGBA", (w, hh), body[o + 88:o + 88 + w * hh * 4], "raw", "BGRA", 0, -1)
        recs.append(dict(id=h[4], frames=h[7], delay=h[10], hot=(h[13], h[14]), scale=scale,
                         image=im, raw_header=body[o:o + 88]))
        o += h[2]
    return b[:hs], recs, info


def record_bytes(cid, strip, frames, delay, hot, scale):
    w, h = strip.size
    px = strip.convert("RGBA").tobytes("raw", "BGRA", 0, -1)
    head = struct.pack("<20I", 2, 88, 88 + len(px), 3, cid, 1, 0, frames, w, h, delay,
                       2 if frames > 1 else 0, 0, hot[0], hot[1], 88, len(px), 88, 0, 0)
    return head + struct.pack("<d", scale) + px


def write(path, records, info=("", "", "", "", "", "")):
    """records: iterable of (cid, strip_image, frames, delay_ms, (hx, hy), scale)
    info: (name, author, version, url, email, extra) stored as UTF-16 strings
    in front of the records; header 0x88.. holds (byte length, running end) pairs."""
    strs = [(t + "\0").encode("utf-16le") if t else b"" for t in info]
    body = b"".join(strs) + b"".join(record_bytes(*r) for r in records)
    comp = zlib.compress(body, 9)
    hdr = bytearray(184)
    struct.pack_into("<4I", hdr, 0, 1, 184, len(body), 2003)
    hdr[0x10:0x10 + len(COPYRIGHT)] = COPYRIGHT
    struct.pack_into("<I", hdr, 0x68, 1)
    struct.pack_into("<I", hdr, 0x74, 1)
    struct.pack_into("<I", hdr, 0x78, len(comp))
    end = 0
    for i, t in enumerate(strs):
        end += len(t)
        struct.pack_into("<2I", hdr, 0x88 + 8 * i, len(t), end)
    with open(path, "wb") as fh:
        fh.write(bytes(hdr) + comp)


if __name__ == "__main__":
    # round-trip self-test against an installed theme
    import sys
    src = sys.argv[1]
    hdr, recs, info = read(src)
    rebuilt = [record_bytes(r["id"], r["image"], r["frames"], r["delay"], r["hot"], r["scale"])
               for r in recs]
    same = sum(rb == r["raw_header"] + r["image"].tobytes("raw", "BGRA", 0, -1)
               for rb, r in zip(rebuilt, recs))
    print(f"{len(recs)} records, {same} rebuilt byte-identical")
    print("info:", info)
