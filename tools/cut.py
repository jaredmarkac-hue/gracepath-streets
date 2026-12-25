#!/usr/bin/env python3
"""Writes the list of bands for osmium to cut out of the state extract in one pass."""
import json
import sys

out_dir, west, east = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
extracts = []
for south in sys.argv[4:]:
    s = float(south)
    # A little extra on every side, so things that cross a band's edge are whole in both bands.
    extracts.append({"output": "band-%s.osm.pbf" % south, "bbox": [west - 0.02, s - 0.02, east + 0.02, s + 0.52]})
json.dump({"directory": out_dir, "extracts": extracts}, sys.stdout, indent=1)
