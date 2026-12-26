#!/usr/bin/env python3
"""Joins the rows of Arizona, Nevada and Utah packs into one list per state, checks every pack, and
says what a phone would get in towns people drive to:
python3 tools/states_check.py <folder of rows> <folder for the lists>"""
import collections
import glob
import json
import os
import struct
import sys
import zlib

from build_cells import DEG, PER_CELL

TOWNS = {
    "Lake Havasu City": (34.4839, -114.3225), "London Bridge": (34.4717, -114.3475), "Parker": (34.1500, -114.2891),
    "Needles": (34.8481, -114.6141), "Bullhead City": (35.1359, -114.5286), "Laughlin": (35.1678, -114.5730),
    "Kingman": (35.1894, -114.0530), "Las Vegas": (36.1147, -115.1728), "Mesquite": (36.8055, -114.0672),
    "Phoenix": (33.4484, -112.0740), "Flagstaff": (35.1983, -111.6513), "Tucson": (32.2226, -110.9747),
    "Yuma": (32.6927, -114.6277), "Page": (36.9147, -111.4558), "Reno": (39.5296, -119.8138),
    "St. George": (37.0965, -113.5684), "Salt Lake City": (40.7608, -111.8910), "Moab": (38.5733, -109.5498),
}
MB = 1024.0 * 1024.0


def read_pack(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"GPS1":
        sys.exit("not a pack: " + path)
    length = struct.unpack("<I", data[4:8])[0]
    index = json.loads(zlib.decompress(data[8:8 + length], -15))
    base = 8 + length
    tiles = {}
    for key, at, size in zip(index["keys"], index["at"], index["len"]):
        tiles[key] = json.loads(zlib.decompress(data[base + at:base + at + size], -15)) if size else None
    return tiles


def main():
    rows, lists = sys.argv[1], sys.argv[2]
    owner = {}
    for state in ("arizona", "nevada", "utah"):
        packs, made = {}, None
        for path in sorted(glob.glob(os.path.join(rows, state, "list-*.json"))):
            with open(path) as f:
                part = json.load(f)
            made = part["made"]
            for name, size in part["packs"].items():
                file = os.path.join(rows, state, name + ".pack")
                if not os.path.exists(file) or os.path.getsize(file) != size:
                    sys.exit("missing or wrong size: " + name)
                if name in owner:
                    sys.exit("in two states: " + name)
                owner[name] = state
                packs[name] = size
        os.makedirs(os.path.join(lists, state), exist_ok=True)
        with open(os.path.join(lists, state, "packs.json"), "w") as f:
            json.dump({"packs": packs, "made": made}, f, separators=(",", ":"))
        order = sorted(packs.values())
        rowset = [int(n.split("_")[0]) for n in packs]
        colset = [int(n.split("_")[1]) for n in packs]
        print("%s: %d packs, %.1f MB in all, middle one %.2f MB, biggest %.1f MB (%s), rows %d to %d, columns %d to %d" % (
            state, len(packs), sum(order) / MB, order[len(order) // 2] / MB, order[-1] / MB, max(packs, key=packs.get),
            min(rowset), max(rowset), min(colset), max(colset)))
        if len(packs) > 990:
            sys.exit("too many packs for one release")
    for town, (lat, lng) in TOWNS.items():
        a, b = int(lat // DEG), int(lng // DEG)
        name = "%d_%d" % (a // PER_CELL, b // PER_CELL)
        if name not in owner:
            print("%s: area %s is NOT in these packs" % (town, name))
            continue
        path = os.path.join(rows, owner[name], name + ".pack")
        tiles = read_pack(path)
        near = [t for k, t in tiles.items() if t and all(abs(int(v) - w) <= 3 for v, w in zip(k.split("_"), (a, b)))]
        streets = collections.Counter(r["n"] for t in near for r in t["roads"] if r.get("n"))
        full = [t for t in tiles.values() if t]
        spots = collections.Counter(s["k"] for t in full for s in t.get("spots") or [])
        print("%s: %s pack %s, %.1f MB, tiles %d (%d with something), buildings %d, places %d, lights %d, stop signs %d, cameras %d, water pieces %d, limits on %d of %d road pieces; streets nearby: %s" % (
            town, owner[name], name, os.path.getsize(path) / MB, len(tiles), len(full), sum(len(t["buildings"]) for t in full),
            sum(len(t.get("places") or []) for t in full), spots[0], spots[1], spots[2],
            sum(1 for t in full for x in t["areas"] if x["k"] == 1),
            sum(1 for t in full for r in t["roads"] if r.get("ms")), sum(len(t["roads"]) for t in full),
            ", ".join(n for n, _ in streets.most_common(6))))


if __name__ == "__main__":
    main()
