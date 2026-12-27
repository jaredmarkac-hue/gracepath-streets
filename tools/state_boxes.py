#!/usr/bin/env python3
"""Writes the list osmium cuts the big extract by, one box per state with a little to spare:
python3 tools/state_boxes.py <plan.json> <out folder> <boxes.json>"""
import json
import sys


def main():
    with open(sys.argv[1]) as f:
        rows = json.load(f)["state_rows"]
    extracts = []
    for state, r in sorted(rows.items()):
        south, north = min(int(k) for k in r) * 0.25, max(int(k) for k in r) * 0.25 + 0.25
        west, east = min(v[0] for v in r.values()) * 0.25, max(v[1] for v in r.values()) * 0.25 + 0.25
        extracts.append({"output": state + "/streets.osm.pbf", "bbox": [west - 0.05, south - 0.05, east + 0.05, north + 0.05]})
    with open(sys.argv[3], "w") as f:
        json.dump({"directory": sys.argv[2], "extracts": extracts}, f, indent=1)
    print(json.dumps(extracts))


if __name__ == "__main__":
    main()
