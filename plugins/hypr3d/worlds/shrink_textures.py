#!/usr/bin/env python3
"""Shrinks the small textures inside exported .glb files, so a world loads faster and takes less video memory.
Room surfaces keep their size. Geometry and UVs are not touched, so a world's baked light stays valid.
Usage: shrink_textures.py WORLD_DIR [--limit 512] [--keep 2048] [--only name,name]"""
import io
import json
import pathlib
import struct
import sys

from PIL import Image


def shrink(path, limit, keep):
    data = path.read_bytes()
    magic, version, _ = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        return 0, 0, 0
    length, kind = struct.unpack_from("<I4s", data, 12)
    doc = json.loads(data[20:20 + length])
    at = 20 + length
    blob_len, _ = struct.unpack_from("<I4s", data, at)
    blob = data[at + 8:at + 8 + blob_len]
    views = doc.get("bufferViews", [])
    replaced = {}
    for image in doc.get("images", []):
        if "bufferView" not in image:
            continue
        view = views[image["bufferView"]]
        raw = blob[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
        im = Image.open(io.BytesIO(raw))
        if max(im.size) >= keep or max(im.size) <= limit:
            continue
        scale = limit / max(im.size)
        small = im.resize((max(int(im.width * scale), 1), max(int(im.height * scale), 1)), Image.LANCZOS)
        out = io.BytesIO()
        has_alpha = small.mode in ("RGBA", "LA") and small.getchannel("A").getextrema()[0] < 255
        if has_alpha:
            small.save(out, "PNG", optimize=False)
            image["mimeType"] = "image/png"
        else:
            small.convert("RGB").save(out, "JPEG", quality=88)
            image["mimeType"] = "image/jpeg"
        replaced[image["bufferView"]] = out.getvalue()
    if not replaced:
        return len(data), len(data), 0
    # Lay the binary chunk out again, in the order it had, with the new pictures in their places.
    parts = []
    cursor = 0
    for index in sorted(range(len(views)), key=lambda i: views[i].get("byteOffset", 0)):
        view = views[index]
        chunk = replaced.get(index) or blob[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
        pad = -cursor % 4
        parts.append(b"\0" * pad)
        cursor += pad
        view["byteOffset"] = cursor
        view["byteLength"] = len(chunk)
        parts.append(chunk)
        cursor += len(chunk)
    new_blob = b"".join(parts)
    new_blob += b"\0" * (-len(new_blob) % 4)
    doc["buffers"][0]["byteLength"] = len(new_blob)
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(new_blob)
    temp = path.with_suffix(".glb.tmp")
    with temp.open("wb") as f:
        f.write(struct.pack("<4sII", b"glTF", version, total))
        f.write(struct.pack("<I4s", len(text), b"JSON") + text)
        f.write(struct.pack("<I4s", len(new_blob), b"BIN\0") + new_blob)
    temp.replace(path)
    return len(data), total, len(replaced)


def main():
    args = sys.argv[1:]
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else 512
    keep = int(args[args.index("--keep") + 1]) if "--keep" in args else 2048
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else None
    before = after = 0
    for path in sorted(pathlib.Path(args[0]).glob("*.glb")):
        if only and path.stem not in only:
            continue
        a, b, n = shrink(path, limit, keep)
        before += a
        after += b
        if n:
            print(f"{path.name}: {a >> 20} -> {b >> 20} MB, {n} pictures", flush=True)
    print(f"all: {before >> 20} -> {after >> 20} MB", flush=True)


if __name__ == "__main__":
    main()
