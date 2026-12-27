#!/usr/bin/env python3
"""Holds a state's packs against the list that was checked, and prints "name.pack size" for each:
python3 tools/west_ready.py <folder with the packs> <checked packs.json>"""
import json
import os
import sys


def main():
    folder, listing = sys.argv[1], sys.argv[2]
    with open(listing) as f:
        packs = json.load(f)["packs"]
    here = {n[:-5]: os.path.getsize(os.path.join(folder, n)) for n in os.listdir(folder) if n.endswith(".pack")}
    if here != packs:
        wrong = sorted(set(here.items()) ^ set(packs.items()))
        sys.exit("the packs are not the ones that were checked: %d differ, %s" % (len(wrong), wrong[:5]))
    if not packs or len(packs) > 990:
        sys.exit("%d packs can't go in one release" % len(packs))
    for name, size in sorted(packs.items()):
        print("%s.pack %d" % (name, size))


if __name__ == "__main__":
    main()
