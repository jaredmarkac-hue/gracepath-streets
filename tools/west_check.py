#!/usr/bin/env python3
"""Checks the seven western states' packs and says what a phone would get:
python3 tools/west_check.py <folder of rows> <region folder> <folder of the published lists> <out folder>

Every pack is opened. Then the state lines: every tile of every covered state must be held by some
pack, the new ones or the published ones beside them, and the big roads must run on across the line.
The published lists are <folder>/<release>/packs.json; a published pack next door is fetched to look at."""
import collections
import glob
import json
import math
import multiprocessing
import os
import sys
import urllib.request

import numpy as np
import shapely

from build_cells import DEG, PER_CELL, squeeze, write_packs
from states_check import read_pack
from states_plan import BESIDE, STATES, everything, outline, tile_centres

HOME = "https://github.com/jaredmarkac-hue/gracepath-streets/releases/download/"
PUBLISHED = {"arizona": "arizona-1", "nevada": "nevada-1", "utah": "utah-1", "california": "california-4"}
MB = 1024.0 * 1024.0
# State: a big city, small towns, and mountain or lake places.
TOWNS = [
    ("oregon", "Portland", 45.5152, -122.6784), ("oregon", "Bend", 44.0582, -121.3153), ("oregon", "Joseph", 45.3543, -117.2296),
    ("oregon", "Government Camp", 45.3040, -121.7540), ("oregon", "Cannon Beach", 45.8918, -123.9615),
    ("washington", "Seattle", 47.6062, -122.3321), ("washington", "Spokane", 47.6588, -117.4260), ("washington", "Winthrop", 48.4779, -120.1862),
    ("washington", "Chelan", 47.8407, -120.0165), ("washington", "Leavenworth", 47.5962, -120.6615),
    ("idaho", "Boise", 43.6150, -116.2023), ("idaho", "Salmon", 45.1757, -113.8959), ("idaho", "Coeur d'Alene", 47.6777, -116.7805),
    ("idaho", "McCall", 44.9110, -116.0987),
    ("montana", "Billings", 45.7833, -108.5007), ("montana", "Choteau", 47.8125, -112.1836), ("montana", "Polson", 47.6936, -114.1632),
    ("montana", "Whitefish", 48.4111, -114.3376),
    ("wyoming", "Cheyenne", 41.1400, -104.8202), ("wyoming", "Lusk", 42.7625, -104.4522), ("wyoming", "Jackson", 43.4799, -110.7624),
    ("wyoming", "Old Faithful", 44.4605, -110.8281),
    ("colorado", "Denver", 39.7392, -104.9903), ("colorado", "Lamar", 38.0872, -102.6208), ("colorado", "Grand Lake", 40.2522, -105.8231),
    ("colorado", "Dillon", 39.6303, -106.0434), ("colorado", "Durango", 37.2753, -107.8801),
    ("new-mexico", "Albuquerque", 35.0844, -106.6504), ("new-mexico", "Tucumcari", 35.1717, -103.7250),
    ("new-mexico", "Elephant Butte", 33.1840, -107.2280), ("new-mexico", "Red River", 36.7081, -105.4061),
]
AROUND = 6   # tiles each way kept for a look


def length_km(p):
    total = 0.0
    for i in range(0, len(p) - 2, 2):
        dy = (p[i + 2] - p[i]) * 0.11132
        dx = (p[i + 3] - p[i + 1]) * 0.11132 * math.cos(math.radians(p[i] / 1e6))
        total += math.hypot(dx, dy)
    return total / 1000.0


def tally(tiles):
    """What is in some tiles, and how well the houses along home streets are drawn."""
    c = collections.Counter()
    for t in tiles:
        if not t:
            continue
        c["tiles"] += 1
        c["buildings"] += len(t["buildings"])
        c["roads"] += len(t["roads"])
        c["limits"] += sum(1 for r in t["roads"] if r.get("ms"))
        c["places"] += len(t.get("places") or [])
        for s in t.get("spots") or []:
            c[("lights", "stops", "cameras")[s["k"]]] += 1
        c["water"] += sum(1 for x in t["areas"] if x["k"] == 1)
        c["trees"] += len(t.get("trees") or []) // 2
        km = sum(length_km(r["p"]) for r in t["roads"] if r["c"] == 5)
        c["home_m"] += int(km * 1000)
        if km >= 0.8:   # a tile with real home streets in it, not one ranch road
            c["home_tiles"] += 1
            if len(t["buildings"]) < 6 * km:
                c["bare_tiles"] += 1
    return c


def open_one(job):
    state, name, path, want = job
    tiles = read_pack(path)
    lost = [k for k in want if k not in tiles]
    extra = len(tiles) - (len(want) - len(lost))
    return state, name, tally(tiles.values()), lost, extra


def say(c):
    bare = 100.0 * c["bare_tiles"] / c["home_tiles"] if c["home_tiles"] else 0
    return ("buildings %d, places %d, lights %d, stop signs %d, cameras %d, trees %d, water pieces %d, speed limits on %d of %d road pieces, "
            "home streets %d km, tiles of home streets %d, almost no houses drawn in %d%% of them" % (
                c["buildings"], c["places"], c["lights"], c["stops"], c["cameras"], c["trees"], c["water"], c["limits"], c["roads"],
                c["home_m"] // 1000, c["home_tiles"], round(bare)))


def main():
    rows, region, lists, out = sys.argv[1:5]
    failed = []
    owner = {}
    for state in STATES:
        packs, made = {}, None
        for path in sorted(glob.glob(os.path.join(rows, state, "list-*.json"))):
            with open(path) as f:
                part = json.load(f)
            made = part["made"]
            for name, size in part["packs"].items():
                file = os.path.join(rows, state, name + ".pack")
                if not os.path.exists(file) or os.path.getsize(file) != size:
                    sys.exit("missing or wrong size: %s %s" % (state, name))
                if name in owner:
                    sys.exit("in two states: " + name)
                owner[name] = state
                packs[name] = size
        if not packs:
            failed.append(state + " has no packs")
            continue
        os.makedirs(os.path.join(out, state), exist_ok=True)
        with open(os.path.join(out, state, "packs.json"), "w") as f:
            json.dump({"packs": packs, "made": made}, f, separators=(",", ":"))
        order = sorted(packs.values())
        ra = [int(n.split("_")[0]) for n in packs]
        rb = [int(n.split("_")[1]) for n in packs]
        print("%s: %d packs, %.1f MB in all, middle one %.2f MB, biggest %.1f MB (%s), rows %d to %d, columns %d to %d" % (
            state, len(packs), sum(order) / MB, order[len(order) // 2] / MB, order[-1] / MB, max(packs, key=packs.get),
            min(ra), max(ra), min(rb), max(rb)))
        if len(packs) > 990:
            failed.append(state + " has too many packs for one release")

    # Every tile of the covered states, area by area.
    with open(os.path.join(region, "plan.json")) as f:
        plan = json.load(f)["cells"]
    whole = everything(region)
    shapely.prepare(whole)
    shapes = {n: outline(region, n) for n in STATES + BESIDE}
    for s in shapes.values():
        shapely.prepare(s)
    old = {}
    for state in BESIDE:
        with open(os.path.join(lists, PUBLISHED[state], "packs.json")) as f:
            for name in json.load(f)["packs"]:
                # The other states' sets are looked at before California's.
                if state != "california" or name not in old:
                    old[name] = PUBLISHED[state]

    def tiles_of(cell):
        ca, cb = (int(v) for v in cell.split("_"))
        lng, lat = tile_centres(ca, cb)
        hit = shapely.contains_xy(whole, lng, lat)
        return ["%d_%d" % (ca * PER_CELL + i, cb * PER_CELL + j) for i, j in zip(*np.nonzero(hit))]

    jobs = [(owner[n], n, os.path.join(rows, owner[n], n + ".pack"), tiles_of(n)) for n in sorted(owner)]
    totals = collections.defaultdict(collections.Counter)
    with multiprocessing.Pool() as pool:
        for state, name, c, lost, extra in pool.imap_unordered(open_one, jobs, chunksize=8):
            totals[state].update(c)
            if lost or extra:
                failed.append("%s %s: %d tiles missing, %d not expected" % (state, name, len(lost), extra))
    for state in STATES:
        print("%s has: %s" % (state, say(totals[state])))
    empty = [n for n in plan if n not in owner]
    print("areas with nothing on the map at all, so no pack: %d of %d" % (len(empty), len(plan)))

    # The published areas right beside the new ones: whole to their edges, or is there a gap?
    beside = set()
    for name in plan:
        ca, cb = (int(v) for v in name.split("_"))
        for da in (-1, 0, 1):
            for db in (-1, 0, 1):
                near = "%d_%d" % (ca + da, cb + db)
                if near not in plan:
                    beside.add(near)
    os.makedirs("beside", exist_ok=True)
    held = {}
    gaps = checked = 0

    def tiles_in(name):
        if name not in held:
            if name in owner:
                held[name] = read_pack(os.path.join(rows, owner[name], name + ".pack"))
            elif name in old and name not in plan:
                path = os.path.join("beside", name + ".pack")
                if not os.path.exists(path):
                    urllib.request.urlretrieve(HOME + old[name] + "/" + name + ".pack", path)
                held[name] = read_pack(path)
            else:
                held[name] = {}
        return held[name]

    for name in sorted(beside):
        want = tiles_of(name)
        if not want:
            continue
        checked += 1
        if name not in old:
            print("beside the new areas, %s has %d covered tiles and no pack anywhere" % (name, len(want)))
            gaps += len(want)
            continue
        have = tiles_in(name)
        lost = [k for k in want if k not in have]
        if lost:
            gaps += len(lost)
            print("published area %s (%s) lacks %d of %d covered tiles" % (name, old[name], len(lost), len(want)))
    print("published areas beside the new ones: %d looked at, %d tiles in no pack" % (checked, gaps))

    # Big roads across the state lines.
    def state_of(key):
        a, b = (int(v) for v in key.split("_"))
        for n, s in shapes.items():
            if shapely.contains_xy(s, (b + 0.5) * DEG, (a + 0.5) * DEG):
                return n
        return None

    def tile(a, b):
        return tiles_in("%d_%d" % (a // PER_CELL, b // PER_CELL)).get("%d_%d" % (a, b))

    crossings = {}
    for name in sorted(plan):
        ca, cb = (int(v) for v in name.split("_"))
        box = shapely.box(cb * 0.25 - DEG, ca * 0.25 - DEG, (cb + 1) * 0.25 + DEG, (ca + 1) * 0.25 + DEG)
        if sum(1 for s in shapes.values() if s.intersects(box)) < 2:
            continue
        for key, t in list(tiles_in(name).items()):
            big = {r.get("n") for r in (t or {"roads": []})["roads"] if r["c"] <= 2 and r.get("n")}
            if not big:
                continue
            here = state_of(key)
            a, b = (int(v) for v in key.split("_"))
            for da, db in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                there = state_of("%d_%d" % (a + da, b + db))
                if there is None or here is None or there == here:
                    continue
                other = tile(a + da, b + db)
                for road in big:
                    if other and any(r["c"] <= 2 for r in other["roads"]):
                        crossings.setdefault((*sorted((here, there)), road), (a, b))
    good, broken, seen = 0, [], collections.Counter()
    for (one, two, road), (a, b) in sorted(crossings.items()):
        parent = {}

        def root(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        ends = {one: set(), two: set()}
        for i in range(a - 5, a + 6):
            for j in range(b - 5, b + 6):
                t = tile(i, j)
                side = state_of("%d_%d" % (i, j))
                for r in (t or {}).get("roads", []) + ((t or {}).get("tunnels") or []):
                    pts = list(zip(r["p"][::2], r["p"][1::2]))
                    for p, q in zip(pts, pts[1:]):
                        parent[root(p)] = root(q)
                    if r["c"] <= 2 and side in ends:
                        ends[side].update(pts)
        joined = {root(p) for p in ends[one]} & {root(p) for p in ends[two]}
        if joined:
            good += 1
            seen[(one, two)] += 1
        else:
            broken.append("%s to %s, %s near %.3f, %.3f" % (one, two, road, a * DEG, b * DEG))
    print("big roads followed across a state line: %d run on, %d do not" % (good, len(broken)))
    print("  " + "; ".join("%s to %s %d" % (*k, n) for k, n in sorted(seen.items())))
    for (one, two, road), (a, b) in sorted(crossings.items()):
        if road.startswith("I-"):
            print("  %s: %s to %s at %.3f, %.3f" % (road, one, two, a * DEG, b * DEG))
    for line in broken:
        print("  BROKEN " + line)

    # The test towns, and a small pack of each to draw from.
    looks = {}
    for state, town, lat, lng in TOWNS:
        a, b = int(math.floor(lat / DEG)), int(math.floor(lng / DEG))
        around = {(i, j): tile(i, j) for i in range(a - AROUND, a + AROUND + 1) for j in range(b - AROUND, b + AROUND + 1)}
        name = "%d_%d" % (a // PER_CELL, b // PER_CELL)
        streets = collections.Counter(r["n"] for (i, j), t in around.items() if t and abs(i - a) <= 2 and abs(j - b) <= 2 for r in t["roads"] if r.get("n"))
        size = os.path.getsize(os.path.join(rows, owner[name], name + ".pack")) / MB if name in owner else 0
        print("%s, %s: area %s in %s, %.1f MB; within 2 miles: %s; streets: %s" % (
            town, state, name, owner.get(name), size, say(tally(around.values())), ", ".join(n for n, _ in streets.most_common(6))))
        looks[town] = [("%d_%d" % k, squeeze(json.dumps(t, separators=(",", ":"), ensure_ascii=False).encode()) if t else b"")
                       for k, t in around.items() if t is not None or "%d_%d" % k in tiles_in("%d_%d" % (k[0] // PER_CELL, k[1] // PER_CELL))]
    os.makedirs(os.path.join(out, "look"), exist_ok=True)
    for town, tiles in looks.items():
        write_packs({(0, 0): tiles}, "one")
        if os.path.exists("one/0_0.pack"):
            os.replace("one/0_0.pack", os.path.join(out, "look", town.lower().replace(" ", "-").replace("'", "") + ".pack"))
    if failed:
        print("%d things wrong:" % len(failed))
        for line in failed[:40]:
            print("  " + line)
        sys.exit(1)


if __name__ == "__main__":
    main()
