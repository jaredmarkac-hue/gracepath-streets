#!/usr/bin/env python3
"""Decides which area packs Arizona, Nevada and Utah need, and which state's release each goes in:
python3 tools/states_plan.py <folder with the .poly outlines> <plan.json>

An area that touches one of the three states is built whole, the California side of the river
included, so a border town and its lake come in one pack. It goes to the state that fills most of it."""
import json
import sys

import numpy as np
import shapely
from shapely.geometry import Polygon

from build_cells import DEG, PER_CELL, read_poly

STATES = ["arizona", "nevada", "utah"]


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


def everything(folder):
    """All four states as one shape, with any hairline between two outlines closed."""
    shape = shapely.union_all([outline(folder, n) for n in STATES + ["california"]])
    return shape.buffer(0.01).buffer(-0.01)


def tile_centres(ca, cb):
    a = np.arange(ca * PER_CELL, (ca + 1) * PER_CELL)
    b = np.arange(cb * PER_CELL, (cb + 1) * PER_CELL)
    lng, lat = np.meshgrid((b + 0.5) * DEG, (a + 0.5) * DEG)
    return lng, lat


def main():
    folder, out = sys.argv[1], sys.argv[2]
    shapes = {n: outline(folder, n) for n in STATES}
    for s in shapes.values():
        shapely.prepare(s)
    whole = everything(folder)
    shapely.prepare(whole)
    west, south, east, north = shapely.union_all(list(shapes.values())).bounds
    size = PER_CELL * DEG
    cells, rows, part = {}, {}, 0
    for ca in range(int(np.floor(south / size)), int(np.floor(north / size)) + 1):
        for cb in range(int(np.floor(west / size)), int(np.floor(east / size)) + 1):
            lng, lat = tile_centres(ca, cb)
            count = {n: int(shapely.contains_xy(s, lng, lat).sum()) for n, s in shapes.items()}
            best = max(STATES, key=lambda n: count[n])
            if count[best] == 0:
                continue
            cells["%d_%d" % (ca, cb)] = best
            low, high = rows.get(ca, (cb, cb))
            rows[ca] = (min(low, cb), max(high, cb))
            if int(shapely.contains_xy(whole, lng, lat).sum()) < PER_CELL * PER_CELL:
                part += 1
    with open(out, "w") as f:
        json.dump({"cells": cells, "rows": {str(k): v for k, v in sorted(rows.items())}}, f)
    print("outlines: " + ", ".join("%s %s" % (n, [round(v, 3) for v in s.bounds]) for n, s in shapes.items()))
    print("areas: " + ", ".join("%s %d" % (n, sum(1 for v in cells.values() if v == n)) for n in STATES)
          + "; %d on the outer edge are only part covered" % part)


if __name__ == "__main__":
    main()
