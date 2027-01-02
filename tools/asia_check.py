#!/usr/bin/env python3
"""Checks one set of Japan's or Thailand's packs and says what a phone would get:
python3 tools/asia_check.py <folder with every part of the set> <region folder> <country> <set> <out folder>

Every pack is opened and every tile in it looked at. Stops with an error when a pack is missing,
the wrong size or can't be read, when a tile inside the country is in no pack, or when something
that makes the country different (its own limits, railways, stations, two scripts) never shows up."""
import collections
import glob
import json
import math
import multiprocessing
import os
import sys

import numpy as np
import shapely

from asia_plan import outline, tile_centres
from build_cells import PER_CELL, squeeze, write_packs
from states_check import read_pack

DEG = 0.005
MB = 1024.0 * 1024.0
AROUND = 4   # tiles each way kept for a look
TOWNS = {
    "japan-tokyo": [("Shinjuku", 35.6905, 139.6995), ("Shibuya", 35.6595, 139.7005), ("Tokyo Station", 35.6812, 139.7671), ("Ginza", 35.6717, 139.7650),
                    ("Asakusa", 35.7110, 139.7965), ("Haneda", 35.5494, 139.7798), ("Narita Airport", 35.7720, 140.3929), ("Yokohama", 35.4658, 139.6223),
                    ("Kamakura", 35.3190, 139.5506), ("Hakone", 35.2324, 139.1069), ("Kawaguchiko", 35.4983, 138.7687), ("Setagaya", 35.6464, 139.6533)],
    "japan-hiroshima": [("Hiroshima Station", 34.3978, 132.4752), ("Peace Park", 34.3926, 132.4526), ("Miyajima", 34.2973, 132.3196), ("Miyajimaguchi", 34.3119, 132.3030), ("Iwakuni", 34.1675, 132.1783)],
    "thailand-bangkok": [("Sukhumvit Asok", 13.7373, 100.5606), ("Siam", 13.7456, 100.5341), ("Grand Palace", 13.7500, 100.4913), ("Khao San", 13.7589, 100.4974), ("Silom", 13.7286, 100.5340),
                         ("Suvarnabhumi", 13.6900, 100.7501), ("Don Mueang", 13.9126, 100.6067), ("Ayutthaya", 14.3532, 100.5689), ("Pattaya", 12.9276, 100.8771)],
    "japan-kansai": [("Kyoto", 34.9858, 135.7588), ("Osaka", 34.6687, 135.5013), ("Nara", 34.6851, 135.8048)],
    "japan-chubu": [("Nagoya", 35.1709, 136.8815), ("Takayama", 36.1408, 137.2510)],
    "japan-kanto": [("Nikko", 36.7199, 139.6982), ("Karuizawa side", 36.3219, 139.0033)],
    "japan-hokkaido": [("Sapporo", 43.0621, 141.3544)], "japan-tohoku": [("Sendai", 38.2602, 140.8824)],
    "japan-chugoku": [("Okayama", 34.6663, 133.9180)], "japan-shikoku": [("Matsuyama", 33.8392, 132.7657)],
    "japan-kyushu": [("Fukuoka", 33.5897, 130.4207), ("Naha", 26.2124, 127.6809)],
    "thailand-south": [("Phuket Old Town", 7.8840, 98.3890), ("Krabi", 8.0863, 98.9063), ("Koh Samui", 9.5357, 100.0610)],
    "thailand-north": [("Chiang Mai", 18.7883, 98.9853), ("Kanchanaburi", 14.0228, 99.5328)],
    "thailand-east": [("Khon Kaen", 16.4322, 102.8236), ("Khao Yai", 14.7080, 101.4170)],
}
# Drives people really make there, as a few points on the way.
DRIVES = {
    "japan-tokyo": {
        "a day in the middle of Tokyo": [(35.6905, 139.6995), (35.6595, 139.7005), (35.6812, 139.7671), (35.7110, 139.7965)],
        "Narita to Shinjuku": [(35.7720, 140.3929), (35.72, 140.25), (35.68, 140.1), (35.655, 139.95), (35.66, 139.82), (35.6905, 139.6995)],
        "Haneda to Shibuya": [(35.5494, 139.7798), (35.6595, 139.7005)],
        "Shinjuku to Mount Fuji's lakes": [(35.6905, 139.6995), (35.66, 139.45), (35.63, 139.25), (35.61, 139.0), (35.55, 138.9), (35.4983, 138.7687)],
        "Shinjuku to Kamakura": [(35.6905, 139.6995), (35.58, 139.65), (35.4658, 139.6223), (35.3190, 139.5506)],
    },
    "japan-hiroshima": {"Hiroshima to the Miyajima ferry": [(34.3978, 132.4752), (34.38, 132.40), (34.3119, 132.3030), (34.2973, 132.3196)]},
    "thailand-bangkok": {
        "a day in the middle of Bangkok": [(13.7373, 100.5606), (13.7456, 100.5341), (13.7500, 100.4913), (13.7286, 100.5340)],
        "Suvarnabhumi to Sukhumvit": [(13.6900, 100.7501), (13.72, 100.65), (13.7373, 100.5606)],
        "Bangkok to Ayutthaya": [(13.7456, 100.5341), (13.95, 100.6), (14.15, 100.6), (14.3532, 100.5689)],
        "Bangkok to Pattaya": [(13.7373, 100.5606), (13.65, 100.7), (13.45, 100.95), (13.2, 100.98), (12.9276, 100.8771)],
    },
}


def meters(p):
    total = 0.0
    for i in range(0, len(p) - 2, 2):
        dy = (p[i + 2] - p[i]) * 0.11132
        dx = (p[i + 3] - p[i + 1]) * 0.11132 * math.cos(math.radians(p[i] / 1e6))
        total += math.hypot(dx, dy)
    return total


def latin(s):
    return all(ord(c) < 0x250 or 0x1E00 <= ord(c) < 0x2070 for c in s)


def tally(tiles):
    c = collections.Counter()
    for t in tiles:
        if not t:
            continue
        c["tiles"] += 1
        c["buildings"] += len(t["buildings"])
        c["most buildings in a tile"] = max(c["most buildings in a tile"], len(t["buildings"]))
        for b in t["buildings"]:
            c["known heights"] += bool(b.get("hs"))
            c["over 60 m"] += b["h"] > 60
            c["outline points"] += len(b["p"]) // 2
        for r in t["roads"] + (t.get("tunnels") or []):
            m = int(meters(r["p"]))
            c["street m"] += m
            big = r["c"] <= 4
            c["main m"] += m * big
            c["main m one-way"] += m * (big and r["o"])
            c["main m with lanes"] += m * (big and bool(r.get("lt")))
            c["main m with limit"] += m * (big and bool(r.get("mk")))
            c["elevated m"] += m * bool(r.get("b"))
            c["elevated m, 2 levels or more"] += m * ((r.get("b") or 0) >= 2)
            c["mph"] += bool(r.get("ms"))
            if r.get("n"):
                c["named m"] += m
                c["named m in English letters"] += m * latin(r["n"])
                c["named m in both scripts"] += m * bool(r.get("nl"))
            if big:
                c["main m with a name or number"] += m * bool(r.get("n") or r.get("rf"))
                c["main m with English or a number"] += m * bool((r.get("n") and latin(r["n"])) or r.get("rf"))
        c["tunnel pieces"] += len(t.get("tunnels") or [])
        places = t.get("places") or []
        c["places"] += len(places)
        c["tiles at 800 places"] += len(places) >= 800
        c["places in English letters"] += sum(latin(p["n"]) for p in places)
        for s in t.get("spots") or []:
            c[("lights", "stop signs", "cameras")[s["k"]]] += 1
            c["lights with a crossing name"] += bool(s.get("n"))
        for r in t.get("rails") or []:
            m = int(meters(r["p"]))
            c["rail m"] += m
            c["rail m elevated"] += m * bool(r.get("b"))
        for s in t.get("stations") or []:
            c["stations"] += 1
            c["stations in English letters"] += latin(s["n"])
        c["level crossings"] += len(t.get("crossings") or []) // 2
        c["water"] += sum(1 for x in t["areas"] if x["k"] == 1)
        c["trees"] += len(t.get("trees") or []) // 2
        c["foot bridges"] += len(t.get("overs") or [])
        c["driveways"] += len(t.get("drives") or [])
    return c


def share(c, part, whole):
    return "%d%%" % round(100.0 * c[part] / c[whole]) if c[whole] else "none"


def say(c):
    return ("buildings %d (%s with a known height, %d over 60 m), most in one tile %d; streets %d km, main roads %d km: one-way %s, lane count %s, "
            "limit %s, name or number %s, English or a number %s; named streets in English letters %s; elevated %d km, of them %d km two levels up or more; "
            "tunnel pieces %d; places %d (%s English letters); lights %d (%s with a crossing name), stop signs %d; railways %d km (%s elevated), "
            "stations %d (%s English letters), level crossings %d; water %d, trees %d, foot bridges %d, driveways %d" % (
                c["buildings"], share(c, "known heights", "buildings"), c["over 60 m"], c["most buildings in a tile"], c["street m"] // 1000, c["main m"] // 1000,
                share(c, "main m one-way", "main m"), share(c, "main m with lanes", "main m"), share(c, "main m with limit", "main m"),
                share(c, "main m with a name or number", "main m"), share(c, "main m with English or a number", "main m"),
                share(c, "named m in English letters", "named m"), c["elevated m"] // 1000, c["elevated m, 2 levels or more"] // 1000, c["tunnel pieces"],
                c["places"], share(c, "places in English letters", "places"), c["lights"], share(c, "lights with a crossing name", "lights"), c["stop signs"],
                c["rail m"] // 1000, share(c, "rail m elevated", "rail m"), c["stations"], share(c, "stations in English letters", "stations"),
                c["level crossings"], c["water"], c["trees"], c["foot bridges"], c["driveways"]))


def add(into, c):
    for k, v in c.items():
        into[k] = max(into[k], v) if k.startswith("most") else into[k] + v


def open_one(job):
    name, path, want = job
    tiles = read_pack(path)
    lost = [k for k in want if k not in tiles]
    parts = collections.Counter()
    for t in tiles.values():
        for k, v in (t or {}).items():
            if v:
                parts[k] += len(squeeze(json.dumps(v, separators=(",", ":"), ensure_ascii=False).encode()))
    heavy = max(((len(json.dumps(t, separators=(",", ":"), ensure_ascii=False).encode()), k) for k, t in tiles.items() if t), default=(0, ""))
    return name, tally(tiles.values()), lost, len(tiles) - (len(want) - len(lost)), parts, heavy


def main():
    folder, region, country, want_set, out = sys.argv[1:6]
    wrong, packs, made = [], {}, None
    for path in sorted(glob.glob(os.path.join(folder, "list-*.json"))):
        with open(path) as f:
            part = json.load(f)
        made = part["made"]
        for name, size in part["packs"].items():
            file = os.path.join(folder, name + ".pack")
            if name in packs or not os.path.exists(file) or os.path.getsize(file) != size:
                sys.exit("missing, twice or the wrong size: " + name)
            packs[name] = size
    if not packs:
        sys.exit("no packs at all")
    with open(os.path.join(region, "plan.json")) as f:
        plan = json.load(f)
    rows = plan["state_rows"][want_set]
    for r in rows:
        if not os.path.exists(os.path.join(folder, "list-%s.json" % r)):
            wrong.append("row %s was never built" % r)
    os.makedirs(os.path.join(out, want_set), exist_ok=True)
    with open(os.path.join(out, want_set, "packs.json"), "w") as f:
        json.dump({"packs": packs, "made": made}, f, separators=(",", ":"))
    order = sorted(packs.values())
    ra, rb = [int(n.split("_")[0]) for n in packs], [int(n.split("_")[1]) for n in packs]
    print("%s: %d packs, %.1f MB in all, middle one %.2f MB, biggest %.1f MB, rows %d to %d, columns %d to %d (south %.2f, west %.2f, north %.2f, east %.2f)" % (
        want_set, len(packs), sum(order) / MB, order[len(order) // 2] / MB, order[-1] / MB, min(ra), max(ra), min(rb), max(rb),
        min(ra) * 0.25, min(rb) * 0.25, max(ra) * 0.25 + 0.25, max(rb) * 0.25 + 0.25))
    print("the biggest: " + ", ".join("%s %.1f MB" % (n, packs[n] / MB) for n in sorted(packs, key=packs.get, reverse=True)[:10]))
    if len(packs) > 990:
        wrong.append("too many packs for one release")
    whole = outline(region, country)
    shapely.prepare(whole)

    def tiles_of(cell):
        ca, cb = (int(v) for v in cell.split("_"))
        lng, lat = tile_centres(ca, cb)
        hit = shapely.contains_xy(whole, lng, lat)
        return ["%d_%d" % (ca * PER_CELL + i, cb * PER_CELL + j) for i, j in zip(*np.nonzero(hit))]

    strangers = [n for n in packs if plan["cells"].get(n) != want_set]
    if strangers:
        wrong.append("areas that belong to another set: %s" % strangers[:5])
    total, parts, heaviest = collections.Counter(), collections.Counter(), []
    with multiprocessing.Pool() as pool:
        for name, c, lost, extra, p, heavy in pool.imap_unordered(open_one, [(n, os.path.join(folder, n + ".pack"), tiles_of(n)) for n in packs], chunksize=1):
            add(total, c)
            parts.update(p)
            heaviest.append((*heavy, name))
            if lost or extra:
                wrong.append("%s: %d tiles missing, %d not expected" % (name, len(lost), extra))
    print("all of it: " + say(total))
    weigh = sum(parts.values())
    print("what weighs: " + ", ".join("%s %d%%" % (k, round(100.0 * v / weigh)) for k, v in parts.most_common()))
    print("the heaviest tiles, opened: " + ", ".join("%s in %s %.1f MB" % (k, n, s / MB) for s, k, n in sorted(heaviest, reverse=True)[:4]))
    empty = [n for n, s in plan["cells"].items() if s == want_set and n not in packs]
    print("areas with nothing on the map, so no pack: %d%s" % (len(empty), " (%s)" % " ".join(empty) if len(empty) < 15 else ""))
    for kind in ("rail m", "stations", "main m with limit", "main m one-way", "named m in both scripts"):
        if not total[kind]:
            wrong.append("nowhere any: " + kind)
    if total["mph"]:
        wrong.append("%d road pieces carry a limit in miles an hour" % total["mph"])

    held = {}

    def tiles_in(name):
        if name not in held:
            held[name] = read_pack(os.path.join(folder, name + ".pack")) if name in packs else {}
        return held[name]

    for title, points in DRIVES.get(want_set, {}).items():
        # Every area the line passes through, looked at every half mile.
        names = []
        for (a0, b0), (a1, b1) in zip(points, points[1:]):
            n = max(1, int(math.hypot(a1 - a0, b1 - b0) / 0.008))
            for i in range(n + 1):
                name = "%d_%d" % (math.floor((a0 + (a1 - a0) * i / n) / 0.25), math.floor((b0 + (b1 - b0) * i / n) / 0.25))
                if name not in names:
                    names.append(name)
        print("drive, %s: %d areas, %.1f MB (%s)" % (title, len(names), sum(packs.get(n, 0) for n in names) / MB, ", ".join("%s %.1f" % (n, packs.get(n, 0) / MB) for n in names)))

    for town, lat, lng in TOWNS.get(want_set, []):
        a, b = math.floor(lat / DEG + 1e-9), math.floor(lng / DEG + 1e-9)
        around = {}
        for i in range(a - AROUND, a + AROUND + 1):
            for j in range(b - AROUND, b + AROUND + 1):
                here = tiles_in("%d_%d" % (i // PER_CELL, j // PER_CELL))
                if "%d_%d" % (i, j) in here:
                    around[i, j] = here["%d_%d" % (i, j)]
        if not any(around.values()):
            wrong.append(town + " is empty")
            continue
        near = [t for (i, j), t in around.items() if t and abs(i - a) <= 1 and abs(j - b) <= 1]
        streets = collections.Counter("%s [%s]" % (r["n"], r.get("nl") or "-") for t in near for r in t["roads"] if r.get("n") and r["c"] <= 5)
        stops = sorted({"%s [%s]" % (s["n"], s.get("nl") or "-") for t in near for s in t.get("stations") or []})
        tall = sorted((round(x["h"]) for t in near for x in t["buildings"]), reverse=True)[:3]
        print("%s (%d_%d): %s\n    streets: %s\n    stations: %s\n    tallest %s m" % (
            town, a, b, say(tally(around.values())), ", ".join(n for n, _ in streets.most_common(8)), ", ".join(stops[:8]), tall))
        os.makedirs(os.path.join(out, "look"), exist_ok=True)
        write_packs({(0, 0): [("%d_%d" % k, squeeze(json.dumps(t, separators=(",", ":"), ensure_ascii=False).encode()) if t else b"") for k, t in around.items()]}, "one")
        os.replace("one/0_0.pack", os.path.join(out, "look", "%s.pack" % town.lower().replace(" ", "-")))
    if wrong:
        print("NOT READY, %d things wrong:" % len(wrong))
        for line in wrong[:40]:
            print("  " + line)
        sys.exit(1)
    print("CHECK PASSED: " + want_set)


if __name__ == "__main__":
    main()
