"""Windows cursor files: .cur (one cursor, several sizes) and .ani (animated), written and read.

.cur is the .ico layout with type 2: each 16-byte directory entry keeps the hotspot X and Y where
an icon keeps its planes and bit count. The images are 32-bit BMP blocks (BGRA bottom-up, height
doubled, AND mask), as in Windows' own aero cursors. .ani is a RIFF 'ACON' form: an 'anih' header,
then a LIST 'fram' of 'icon' chunks, each one a whole .cur. See references/formats.md.
"""
import io
import struct
from pathlib import Path

from PIL import Image

from cursor_engine import dib_block, replace_file  # noqa: E402

AF_ICON, AF_SEQUENCE = 1, 2


# ── writing ────────────────────────────────────────────────────────────────

def cur_bytes(images: dict, hotspots: dict) -> bytes:
    """A .cur file: images {size: RGBA image}, hotspots {size: (x, y)} in pixels of that size."""
    sizes = sorted(images)
    blocks = [dib_block(images[n]) for n in sizes]
    out = struct.pack("<HHH", 0, 2, len(sizes))
    offset = 6 + 16 * len(sizes)
    for n, block in zip(sizes, blocks):
        w, h = images[n].size
        hx, hy = hotspots[n]
        if not (0 <= hx < w and 0 <= hy < h):
            raise ValueError(f"hotspot {hx},{hy} outside the {w}x{h} image")
        out += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, hx, hy, len(block), offset)
        offset += len(block)
    return out + b"".join(blocks)


def _chunk(cid: bytes, data: bytes) -> bytes:
    """A RIFF chunk; an odd length gets a pad byte that its size does not count."""
    return cid + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")


def ani_bytes(frames: list, jiffies: int, title: str = "", author: str = "") -> bytes:
    """An .ani file from frames (each the bytes of a .cur), shown in order, `jiffies` (1/60 s)
    each, looping. Same layout as Windows' aero_busy.ani: no 'rate' or 'seq ' chunk, flags AF_ICON."""
    n = len(frames)
    body = b"ACON"
    if title or author:
        info = b"INFO"
        if title:
            info += _chunk(b"INAM", title.encode("ascii", "replace") + b"\0")
        if author:
            info += _chunk(b"IART", author.encode("ascii", "replace") + b"\0")
        body += _chunk(b"LIST", info)
    body += _chunk(b"anih", struct.pack("<9I", 36, n, n, 0, 0, 32, 1, jiffies, AF_ICON))
    body += _chunk(b"LIST", b"fram" + b"".join(_chunk(b"icon", f) for f in frames))
    return b"RIFF" + struct.pack("<I", len(body)) + body


def write_cur(path: Path, images: dict, hotspots: dict) -> None:
    replace_file(Path(path), cur_bytes(images, hotspots))


def write_ani(path: Path, frames: list, jiffies: int, title: str = "", author: str = "") -> None:
    replace_file(Path(path), ani_bytes(frames, jiffies, title, author))


# ── reading ────────────────────────────────────────────────────────────────

def _entries(data: bytes, base: int = 0) -> tuple:
    """(type, [entry]) of the .ico/.cur that starts at data[base]; entry = dict(size, hotspot,
    format, image), image being an RGBA image for 32-bit BMP and PNG blocks, else None."""
    reserved, kind, count = struct.unpack_from("<HHH", data, base)
    if reserved or not count or base + 6 + 16 * count > len(data):
        raise ValueError("Invalid cursor directory")
    out = []
    for i in range(count):
        w, h, _, _, hx, hy, size, offset = struct.unpack_from("<BBBBHHII", data, base + 6 + 16 * i)
        if offset < 6 + 16 * count or base + offset + size > len(data):
            raise ValueError("Invalid cursor entry bounds")
        block = data[base + offset: base + offset + size]
        w, h = w or 256, h or 256
        image = None
        if block.startswith(b"\x89PNG"):
            fmt = "png"
            image = Image.open(io.BytesIO(block))
            if image.size != (w, h):
                raise ValueError("PNG size differs from directory")
            image = image.convert("RGBA")
        else:
            hsize, bw, bh2, _, bpp = struct.unpack_from("<IiiHH", block, 0)
            fmt = f"bmp{bpp}"
            if bpp == 32:
                if (bw, bh2) != (w, h * 2) or hsize < 40 or hsize + w * h * 4 > len(block):
                    raise ValueError("Invalid cursor bitmap")
                pixels = block[hsize: hsize + bw * (bh2 // 2) * 4]
                image = Image.frombytes("RGBA", (bw, bh2 // 2), pixels, "raw", "BGRA")
                image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        out.append({"size": w if w == h else (w, h), "hotspot": (hx, hy), "format": fmt, "image": image})
    return kind, out


def read_cursor(path: Path) -> dict:
    """What a .cur or .ani holds: kind, entries (of the .cur, or of each frame), and for an .ani
    its frame count, steps, default rate in jiffies, flags, rates and sequence if any."""
    data = Path(path).read_bytes()
    if data[:4] != b"RIFF":
        kind, entries = _entries(data)
        if kind != 2:
            raise ValueError(f"{path}: type {kind}, not a cursor")
        return {"kind": "cur", "entries": entries}
    if data[8:12] != b"ACON":
        raise ValueError(f"{path}: RIFF but not ACON")
    result = {"kind": "ani", "frames": [], "rates": None, "sequence": None, "info": {}}
    pos, end = 12, 8 + struct.unpack_from("<I", data, 4)[0]
    if end > len(data):
        raise ValueError("Truncated animation")
    while pos + 8 <= end:
        cid, size = data[pos:pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if body + size > end or (cid == b"anih" and size < 36):
            raise ValueError("Invalid animation chunk")
        if cid == b"anih":
            v = struct.unpack_from("<9I", data, body)
            result.update(header_size=v[0], frame_count=v[1], steps=v[2], jiffies=v[7], flags=v[8])
        elif cid == b"rate":
            result["rates"] = list(struct.unpack_from(f"<{size // 4}I", data, body))
        elif cid == b"seq ":
            result["sequence"] = list(struct.unpack_from(f"<{size // 4}I", data, body))
        elif cid == b"LIST":
            ltype, p = data[body:body + 4], body + 4
            while p + 8 <= body + size:
                sid, ssize = data[p:p + 4], struct.unpack_from("<I", data, p + 4)[0]
                if p + 8 + ssize > body + size:
                    raise ValueError("Invalid nested animation chunk")
                if ltype == b"fram" and sid == b"icon":
                    result["frames"].append(_entries(data[p + 8:p + 8 + ssize])[1])
                elif ltype == b"INFO":
                    result["info"][sid.decode("latin-1")] = data[p + 8:p + 8 + ssize].rstrip(b"\0").decode("latin-1")
                p += 8 + ssize + (ssize & 1)
        pos = body + size + (size & 1)
    if "steps" not in result or len(result["frames"]) != result["frame_count"]:
        raise ValueError("Incomplete animation")
    return result


def describe(path: Path) -> str:
    """One line: sizes with their hotspot and format; for an .ani, frames, timing and loop."""
    c = read_cursor(path)
    def sizes(entries):
        return " ".join(f"{e['size']}@{e['hotspot'][0]},{e['hotspot'][1]}:{e['format']}" for e in entries)
    if c["kind"] == "cur":
        return f"{Path(path).name}: cur {sizes(c['entries'])}"
    frames = c["frames"]
    seconds = c["steps"] * c["jiffies"] / 60 if not c["rates"] else sum(c["rates"]) / 60
    extra = (" rate" if c["rates"] else "") + (" seq" if c["sequence"] else "")
    return (f"{Path(path).name}: ani {c['frame_count']} frames, {c['steps']} steps, "
            f"{c['jiffies']} jiffies ({seconds:.2f} s per loop), flags {c['flags']}{extra}; "
            f"frame 0: {sizes(frames[0]) if frames else '-'}")
