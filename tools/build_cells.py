#!/usr/bin/env python3
"""Cuts the tiles into area packs the app fetches as you drive: one pack per quarter
degree, named for its south-west corner, plus packs.json listing them with their sizes."""
import datetime
import json
import os
import struct
import sys
import zlib

DEG = 0.005
PER_CELL = 50   # tiles per pack side: a quarter of a degree, as in the app


def squeeze(raw):
    # Plain DEFLATE with no wrapper: what the iPhone's own "zlib" reader expects.
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(raw) + c.flush()


def read_poly(path):
    """A Geofabrik .poly file: the outline of the area the extract really covers."""
    rings, ring = [], None
    with open(path) as f:
        lines = [l.strip() for l in f if l.strip()]
    for line in lines[1:]:
        if line == "END":
            if ring is not None:
                rings.append(ring)
                ring = None
            continue
        parts = line.split()
        if len(parts) == 1:
            ring = {"hole": parts[0].startswith("!"), "pts": []}
        elif ring is not None and len(parts) >= 2:
            ring["pts"].append((float(parts[0]), float(parts[1])))
    return rings


def inside(rings, lng, lat):
    hit = False
    for ring in rings:
        pts = ring["pts"]
        odd = False
        j = len(pts) - 1
        for i in range(len(pts)):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                odd = not odd
            j = i
        if odd:
            if ring["hole"]:
                return False
            hit = True
    return hit


def write_packs(cells, out_dir):
    """Writes one pack per area and packs.json. `cells` is {(ca, cb): [(tile key, squeezed tile)]}."""
    os.makedirs(out_dir, exist_ok=True)
    made = datetime.date.today().isoformat()
    listing = {}
    total = 0
    biggest = (0, "")
    for (ca, cb), tiles in sorted(cells.items()):
        if not any(blob for _, blob in tiles):
            continue   # nothing but empty land: no pack, so nothing to fetch
        tiles.sort(key=lambda t: t[0])
        keys, at, length, offset = [], [], [], 0
        for key, blob in tiles:
            keys.append(key)
            at.append(offset)
            length.append(len(blob))
            offset += len(blob)
        s, w = ca * PER_CELL * DEG, cb * PER_CELL * DEG
        index = squeeze(json.dumps({
            "keys": keys, "at": at, "len": length, "made": made,
            "box": [round(s, 4), round(w, 4), round(s + PER_CELL * DEG, 4), round(w + PER_CELL * DEG, 4)],
        }, separators=(",", ":")).encode("utf-8"))
        name = "%d_%d" % (ca, cb)
        with open(os.path.join(out_dir, name + ".pack"), "wb") as f:
            f.write(b"GPS1")
            f.write(struct.pack("<I", len(index)))
            f.write(index)
            for _, blob in tiles:
                f.write(blob)
        size = 8 + len(index) + offset
        listing[name] = size
        total += size
        if size > biggest[0]:
            biggest = (size, name)
    with open(os.path.join(out_dir, "packs.json"), "w") as f:
        json.dump({"packs": listing, "made": made}, f, separators=(",", ":"))
    mb = 1024.0 * 1024.0
    print("area packs: %d, all together %.1f MB, biggest %.1f MB (%s)" % (len(listing), total / mb, biggest[0] / mb, biggest[1]))



def main():
    tsv, out_dir = sys.argv[1], sys.argv[2]
    rings = read_poly(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else None
    os.makedirs(out_dir, exist_ok=True)
    cells = {}
    with open(tsv, "rb") as f:
        for line in f:
            line = line.rstrip(b"\n")
            if not line:
                continue
            key, _, body = line.partition(b"\t")
            key = key.decode("ascii")
            a, b = (int(v) for v in key.split("_"))
            if rings is not None and not inside(rings, (b + 0.5) * DEG, (a + 0.5) * DEG):
                # Past the edge of the area the extract covers, the streets were cut off, so those
                # tiles are left out and the app still asks elsewhere for them.
                continue
            cells.setdefault((a // PER_CELL, b // PER_CELL), []).append((key, squeeze(body) if body else b""))

    write_packs(cells, out_dir)


if __name__ == "__main__":
    main()
