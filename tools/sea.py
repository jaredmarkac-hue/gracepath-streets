#!/usr/bin/env python3
"""Cuts the sea to the app's tiles, in the same lines as tools/water.py:
python3 tools/sea.py <water-polygons-split-4326.zip> <plan.json> <sea.tsv>

The map draws the ocean and Puget Sound as a coastline and not as water, so without this the
ground would run on past the beach. The zip is the sea worked out from OpenStreetMap's coastline
by osmdata.openstreetmap.de. Only sea near land is kept: nobody drives where the rest would show."""
import json
import math
import os
import sys

import numpy as np
import pyogrio
import shapely

from build_cells import DEG, PER_CELL
from water import clip, cut

NEAR = 10   # tiles from land, about 3 miles: farther than the app's camera sees


def main():
    zip_path, plan, out_path = sys.argv[1:4]
    with open(plan) as f:
        cells = {tuple(int(v) for v in k.split("_")) for k in json.load(f)["cells"]}
    a_min, b_min = min(a for a, _ in cells) * PER_CELL, min(b for _, b in cells) * PER_CELL
    a_max, b_max = (max(a for a, _ in cells) + 1) * PER_CELL, (max(b for _, b in cells) + 1) * PER_CELL
    ours = np.zeros((a_max - a_min, b_max - b_min), dtype=bool)
    for a, b in cells:
        ours[a * PER_CELL - a_min:(a + 1) * PER_CELL - a_min, b * PER_CELL - b_min:(b + 1) * PER_CELL - b_min] = True
    path = zip_path if not zip_path.endswith(".zip") else "/vsizip/%s/water-polygons-split-4326/water_polygons.shp" % zip_path
    _, _, geometry, _ = pyogrio.raw.read(path, columns=[], bbox=(b_min * DEG, a_min * DEG, b_max * DEG, a_max * DEG))
    found = []
    for shape in shapely.from_wkb(geometry):
        w, s, e, n = shape.bounds
        a0, b0 = max(a_min, math.floor(s / DEG)), max(b_min, math.floor(w / DEG))
        a1, b1 = min(a_max, math.floor(n / DEG) + 1), min(b_max, math.floor(e / DEG) + 1)
        if a1 <= a0 or b1 <= b0:
            continue
        shape = shape.simplify(0.00001)
        if not shape.is_valid:
            shape = shapely.make_valid(shape)
        spans = [(a0, b0, a1, b1)]
        if os.environ.get("STREETS_ABROAD") == "1":
            # Island countries have far more sea than land, so only the areas with land in them are cut.
            spans = [(max(a0, a * PER_CELL), max(b0, b * PER_CELL), min(a1, (a + 1) * PER_CELL), min(b1, (b + 1) * PER_CELL))
                     for a in range(a0 // PER_CELL, (a1 - 1) // PER_CELL + 1) for b in range(b0 // PER_CELL, (b1 - 1) // PER_CELL + 1)
                     if (a, b) in cells]
        for a0, b0, a1, b1 in spans:
            cut(clip(shape, b0 * DEG, a0 * DEG, b1 * DEG, a1 * DEG), a0, b0, a1, b1, found)
    # Land is every tile of ours that isn't sea from edge to edge.
    land = ours.copy()
    for a, b, _, full in found:
        if full:
            land[a - a_min, b - b_min] = False
    near = land.copy()
    for _ in range(NEAR):
        grown = near.copy()
        grown[1:, :] |= near[:-1, :]
        grown[:-1, :] |= near[1:, :]
        grown[:, 1:] |= near[:, :-1]
        grown[:, :-1] |= near[:, 1:]
        near = grown
    lines = whole = 0
    with open(out_path, "w", encoding="utf-8") as out:
        for a, b, poly, full in found:
            if not (ours[a - a_min, b - b_min] and near[a - a_min, b - b_min]):
                continue
            ring = [[round(y, 6), round(x, 6)] for x, y in poly.exterior.coords]
            if poly.area * 111320 * 111320 * math.cos(math.radians(a * DEG)) < 15 or len(ring) < 4:
                continue
            out.write("%d_%d\t\t%s\n" % (a, b, json.dumps(ring, separators=(",", ":"))))
            lines += 1
            whole += full
    print("sea: %d outlines read, %d pieces near land, %d of them whole tiles" % (len(geometry), lines, whole))


if __name__ == "__main__":
    main()
