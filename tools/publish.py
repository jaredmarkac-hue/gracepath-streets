#!/usr/bin/env python3
"""Joins the bands' lists into the one list the app reads, and checks every pack is there."""
import glob
import json
import os
import sys

folder = sys.argv[1]
packs, made = {}, None
for path in sorted(glob.glob(os.path.join(folder, "list-*.json"))):
    with open(path) as f:
        part = json.load(f)
    made = part.get("made") or made
    for name, size in part["packs"].items():
        file = os.path.join(folder, name + ".pack")
        if not os.path.exists(file) or os.path.getsize(file) != size:
            sys.exit("missing or wrong size: " + name)
        packs[name] = size
    os.remove(path)
with open(os.path.join(folder, "packs.json"), "w") as f:
    json.dump({"packs": packs, "made": made}, f, separators=(",", ":"))
total = sum(packs.values()) / 1024.0 / 1024.0
biggest = max(packs.items(), key=lambda kv: kv[1]) if packs else ("-", 0)
print("area packs: %d, all together %.1f MB, biggest %s at %.1f MB" % (len(packs), total, biggest[0], biggest[1] / 1024.0 / 1024.0))
if len(packs) > 990:
    sys.exit("too many packs for one release")
