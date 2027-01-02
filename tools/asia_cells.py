#!/usr/bin/env python3
"""Cuts one row of tiles into one set's area packs:
python3 tools/asia_cells.py <tiles.tsv> <out folder> <plan.json> <folder with the outlines> <country> <set>"""
import json
import sys

import shapely

from asia_plan import outline
from build_cells import DEG, PER_CELL, squeeze, write_packs


def main():
    tsv, out_dir, plan, polys, country, want = sys.argv[1:7]
    with open(plan) as f:
        owner = json.load(f)["cells"]
    whole = outline(polys, country)
    shapely.prepare(whole)
    cells = {}
    with open(tsv, "rb") as f:
        for line in f:
            line = line.rstrip(b"\n")
            if not line:
                continue
            key, _, body = line.partition(b"\t")
            key = key.decode("ascii")
            a, b = (int(v) for v in key.split("_"))
            cell = (a // PER_CELL, b // PER_CELL)
            if owner.get("%d_%d" % cell) != want or not shapely.contains_xy(whole, (b + 0.5) * DEG, (a + 0.5) * DEG):
                continue
            cells.setdefault(cell, []).append((key, squeeze(body) if body else b""))
    write_packs(cells, out_dir)


if __name__ == "__main__":
    main()
