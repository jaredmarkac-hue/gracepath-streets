#!/usr/bin/env python3
"""Sorts the water pieces into one file per state, so each state's build reads only its own:
python3 tools/split_water.py <plan.json> <out folder> <water.tsv> <sea.tsv>"""
import json
import os
import sys

from build_cells import PER_CELL


def main():
    plan, out_dir = sys.argv[1], sys.argv[2]
    with open(plan) as f:
        owner = json.load(f)["cells"]
    files, counts = {}, {}
    for state in sorted(set(owner.values())):
        os.makedirs(os.path.join(out_dir, state), exist_ok=True)
        files[state] = open(os.path.join(out_dir, state, "water.tsv"), "w", encoding="utf-8")
    for path in sys.argv[3:]:
        with open(path, encoding="utf-8") as f:
            for line in f:
                a, b = (int(v) for v in line[:line.index("\t")].split("_"))
                state = owner.get("%d_%d" % (a // PER_CELL, b // PER_CELL))
                if state:
                    files[state].write(line)
                    counts[state] = counts.get(state, 0) + 1
    for f in files.values():
        f.close()
    print("water pieces: " + ", ".join("%s %d" % kv for kv in sorted(counts.items())))


if __name__ == "__main__":
    main()
