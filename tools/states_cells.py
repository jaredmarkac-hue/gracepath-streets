#!/usr/bin/env python3
"""Cuts one row of tiles into area packs, each in its own state's folder:
python3 tools/states_cells.py <tiles.tsv> <out folder> <plan.json> <folder with the .poly outlines> [only this state]"""
import json
import os
import sys

import shapely

from build_cells import DEG, PER_CELL, squeeze, write_packs
from states_plan import everything


def main():
    tsv, out_dir, plan, polys = sys.argv[1:5]
    only = sys.argv[5] if len(sys.argv) > 5 else None
    with open(plan) as f:
        owner = json.load(f)["cells"]
    whole = everything(polys)
    shapely.prepare(whole)
    states = {}
    with open(tsv, "rb") as f:
        for line in f:
            line = line.rstrip(b"\n")
            if not line:
                continue
            key, _, body = line.partition(b"\t")
            key = key.decode("ascii")
            a, b = (int(v) for v in key.split("_"))
            cell = (a // PER_CELL, b // PER_CELL)
            state = owner.get("%d_%d" % cell)
            if state is None or (only and state != only) or not shapely.contains_xy(whole, (b + 0.5) * DEG, (a + 0.5) * DEG):
                continue
            states.setdefault(state, {}).setdefault(cell, []).append((key, squeeze(body) if body else b""))
    for state, cells in sorted(states.items()):
        print(state)
        write_packs(cells, os.path.join(out_dir, state))


if __name__ == "__main__":
    main()
