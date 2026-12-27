#!/usr/bin/env python3
"""Prints the box each state is cut from the big extract by, with a little to spare, one state to a
line ("oregon -124.8,41.9,-116.4,46.4"): python3 tools/state_boxes.py <plan.json>"""
import json
import sys


def main():
    with open(sys.argv[1]) as f:
        rows = json.load(f)["state_rows"]
    for state, r in sorted(rows.items()):
        south, north = min(int(k) for k in r) * 0.25, max(int(k) for k in r) * 0.25 + 0.25
        west, east = min(v[0] for v in r.values()) * 0.25, max(v[1] for v in r.values()) * 0.25 + 0.25
        print(state, "%.2f,%.2f,%.2f,%.2f" % (west - 0.05, south - 0.05, east + 0.05, north + 0.05))


if __name__ == "__main__":
    main()
