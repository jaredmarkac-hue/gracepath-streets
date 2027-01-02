#!/usr/bin/env python3
"""Decides which area packs Japan or Thailand needs, and which release each goes in:
python3 tools/asia_plan.py <japan|thailand> <folder with the .poly outlines> <plan.json> <water-polygons-split-4326.zip> [only these sets]

The places people fly to come in small sets of their own, so each can go out without waiting for
the rest of its country: the boxes below, in quarter degrees. Everything else goes to the region
that fills most of the area. No area is in two sets."""
import json
import sys

import numpy as np
import shapely
from shapely.geometry import Polygon

from build_cells import DEG, PER_CELL, read_poly

# Set name: first and last row, first and last column, as the packs are numbered.
FIRST = {
    "japan": {
        # Tokyo, Yokohama, Kamakura, Hakone, Mount Fuji's lakes, Kawagoe, Narita.
        "japan-tokyo": (140, 144, 554, 563),
        # Hiroshima, Miyajima, Iwakuni, Kure and Hiroshima's airport.
        "japan-hiroshima": (136, 138, 528, 531),
    },
    "thailand": {
        # Bangkok and both airports, Ayutthaya, Samut Prakan, Pattaya.
        "thailand-bangkok": (50, 57, 400, 404),
    },
}
JAPAN = ["hokkaido", "tohoku", "kanto", "chubu", "kansai", "chugoku", "shikoku", "kyushu"]
# Thailand comes in one piece, so the rest of it is split by plain lines: rows, then columns.
THAILAND = {
    "thailand-south": lambda a, b: a < 50,
    "thailand-north": lambda a, b: a >= 50 and b < 405,
    "thailand-east": lambda a, b: a >= 50 and b >= 405,
}


def outline(folder, name):
    shape = Polygon()
    rings = read_poly("%s/%s.poly" % (folder, name))
    for ring in rings:
        if not ring["hole"]:
            shape = shape.union(shapely.make_valid(Polygon(ring["pts"])))
    for ring in rings:
        if ring["hole"]:
            shape = shape.difference(shapely.make_valid(Polygon(ring["pts"])))
    return shape


def tile_centres(ca, cb):
    a = np.arange(ca * PER_CELL, (ca + 1) * PER_CELL)
    b = np.arange(cb * PER_CELL, (cb + 1) * PER_CELL)
    lng, lat = np.meshgrid((b + 0.5) * DEG, (a + 0.5) * DEG)
    return lng, lat


def all_sea(cells, zip_path):
    """The areas with no land in them at all: nothing to drive on, so nothing to build."""
    import pyogrio

    size = PER_CELL * DEG
    keys = sorted(tuple(int(v) for v in k.split("_")) for k in cells)
    box = (min(b for _, b in keys) * size, min(a for a, _ in keys) * size, (max(b for _, b in keys) + 1) * size, (max(a for a, _ in keys) + 1) * size)
    _, _, geometry, _ = pyogrio.raw.read("/vsizip/%s/water-polygons-split-4326/water_polygons.shp" % zip_path, columns=[], bbox=box)
    sea = shapely.from_wkb(geometry)
    tree = shapely.STRtree(sea)
    out = set()
    for a, b in keys:
        w, s = b * size, a * size
        here = [shapely.clip_by_rect(shapely.make_valid(sea[i]), w, s, w + size, s + size) for i in tree.query(shapely.box(w, s, w + size, s + size))]
        if here and shapely.union_all(here).area >= size * size * (1 - 1e-9):
            out.add("%d_%d" % (a, b))
    return out


def sets_of(country):
    rest = ["japan-" + n for n in JAPAN] if country == "japan" else list(THAILAND)
    return list(FIRST[country]) + rest


def main():
    country, folder, out, sea = sys.argv[1:5]
    only = sys.argv[5:] or sets_of(country)
    whole = outline(folder, country)
    shapely.prepare(whole)
    regions = {}
    if country == "japan":
        regions = {"japan-" + n: outline(folder, n) for n in JAPAN}
        for s in regions.values():
            shapely.prepare(s)
    west, south, east, north = whole.bounds
    size = PER_CELL * DEG
    cells, set_rows = {}, {}
    for ca in range(int(np.floor(south / size)), int(np.floor(north / size)) + 1):
        for cb in range(int(np.floor(west / size)), int(np.floor(east / size)) + 1):
            box = shapely.box(cb * size, ca * size, (cb + 1) * size, (ca + 1) * size)
            if not whole.intersects(box):
                continue
            lng, lat = tile_centres(ca, cb)
            if not shapely.contains_xy(whole, lng, lat).any():
                continue
            best = next((n for n, (a0, a1, b0, b1) in FIRST[country].items() if a0 <= ca <= a1 and b0 <= cb <= b1), None)
            if best is None and country == "japan":
                count = {n: int(shapely.contains_xy(r, lng, lat).sum()) for n, r in regions.items()}
                best = max(count, key=count.get)
                if count[best] == 0:
                    continue   # a corner of the country's wide box with somebody else's coast in it
            elif best is None:
                best = next(n for n, rule in THAILAND.items() if rule(ca, cb))
            if best in only:
                cells["%d_%d" % (ca, cb)] = best
    wet = all_sea(cells, sea)
    for name in wet:
        del cells[name]
    for name, best in cells.items():
        ca, cb = (int(v) for v in name.split("_"))
        low, high = set_rows.setdefault(best, {}).get(ca, (cb, cb))
        set_rows[best][ca] = (min(low, cb), max(high, cb))
    with open(out, "w") as f:
        json.dump({"cells": cells, "state_rows": {n: {str(k): v for k, v in sorted(r.items())} for n, r in set_rows.items()}}, f)
    print("areas: " + ", ".join("%s %d" % (n, sum(1 for v in cells.values() if v == n)) for n in only) + "; %d are all sea and left out" % len(wet))


if __name__ == "__main__":
    main()
