#!/usr/bin/env python3
"""Cuts an OpenStreetMap extract into the same kind of answers the app asks the
free map servers for, one file per block of tiles, so the app's own reader can
turn them into World view tiles."""
import json
import math
import os
import sys

import osmium

DEG = 0.005          # one tile, as in the app
BLOCK = 8            # tiles per block side
HIGHWAYS = set("motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|"
               "motorway_link|trunk_link|primary_link|secondary_link|tertiary_link".split("|"))
LEISURE_WAYS = {"park", "pitch", "golf_course", "playground", "garden"}
LANDUSE = {"grass", "meadow", "recreation_ground", "village_green", "forest", "cemetery"}
NATURAL = {"water", "wood", "scrub", "grassland"}
# Paths for people. Only their bridges are kept: the foot and trail bridges a car drives under.
FOOTWAYS = {"footway", "cycleway", "path", "pedestrian"}

# Japan and Thailand: their packs carry railways and stations too, which the packs at home don't.
ABROAD = os.environ.get("STREETS_ABROAD") == "1"
RAILWAYS = {"rail", "narrow_gauge", "subway", "light_rail", "tram", "monorail"}
STATIONS = {"station", "halt", "tram_stop"}


def want_way(t):
    if "building" in t:
        return True
    if ABROAD and t.get("railway") in RAILWAYS and "tunnel" not in t and t.get("service") != "yard":
        return True
    if t.get("highway") in HIGHWAYS:
        return True
    if t.get("highway") in FOOTWAYS and t.get("bridge", "no") != "no":
        return True
    # A row of trees drawn as a line.
    if t.get("natural") == "tree_row":
        return True
    if t.get("leisure") in LEISURE_WAYS or t.get("landuse") in LANDUSE or t.get("natural") in NATURAL:
        return True
    if t.get("amenity") in ("parking", "fuel"):
        return True
    return "name" in t and ("amenity" in t or "shop" in t or "tourism" in t)


def want_node(t):
    if ABROAD and (t.get("railway") in STATIONS or t.get("railway") == "level_crossing"):
        return True
    if t.get("highway") in ("traffic_signals", "stop"):
        return True
    # A tree the map marks by itself.
    if t.get("natural") == "tree":
        return True
    if t.get("man_made") == "surveillance" and t.get("surveillance:type") == "ALPR":
        return True
    if t.get("amenity") == "fuel":
        return True
    return "name" in t and ("amenity" in t or "shop" in t or "tourism" in t or "leisure" in t)


def want_relation(t):
    return "building" in t or t.get("leisure") in ("park", "golf_course")


def big_water(shape):
    """A lake or river too big for one tile. The app keeps an outline whole in a single tile and
    drops the longest ones, so tools/water.py cuts these to the tiles instead."""
    lats = [p["lat"] for p in shape]
    lons = [p["lon"] for p in shape]
    return len(shape) > 1000 or max(lats) - min(lats) > 2 * DEG or max(lons) - min(lons) > 2 * DEG


def main():
    path, out_dir = sys.argv[1], sys.argv[2]
    south, west, north, east = (float(v) for v in sys.argv[3:7])
    # Optional: the lakes and rivers cut to tiles by tools/water.py.
    water = sys.argv[7] if len(sys.argv) > 7 else None
    os.makedirs(out_dir, exist_ok=True)
    a_min, a_max = math.floor(south / DEG + 1e-9), math.ceil(north / DEG - 1e-9) - 1
    b_min, b_max = math.floor(west / DEG + 1e-9), math.ceil(east / DEG - 1e-9) - 1

    # Lines wait in memory per block and are written out in batches, so only one file is open at a time.
    waiting = {}
    held = [0]
    touched = set()
    counts = {"node": 0, "way": 0, "relation": 0}

    def block_of(a, b):
        return (a_min + ((a - a_min) // BLOCK) * BLOCK, b_min + ((b - b_min) // BLOCK) * BLOCK)

    def part_name(key):
        return os.path.join(out_dir, "%d_%d_%d.part" % (key[0], key[1], BLOCK))

    def flush():
        for key, lines in waiting.items():
            if not lines:
                continue
            with open(part_name(key), "a", encoding="utf-8") as handle:
                handle.write("\n".join(lines))
                handle.write("\n")
            touched.add(key)
        waiting.clear()
        held[0] = 0

    def put(element, lat0, lng0, lat1, lng1):
        # Every block the thing's box touches gets a copy; the app's reader keeps the part in its own tiles.
        a0, a1 = math.floor(lat0 / DEG), math.floor(lat1 / DEG)
        b0, b1 = math.floor(lng0 / DEG), math.floor(lng1 / DEG)
        if a1 < a_min or a0 > a_max or b1 < b_min or b0 > b_max:
            return
        a0, a1 = max(a0, a_min), min(a1, a_max)
        b0, b1 = max(b0, b_min), min(b1, b_max)
        line = json.dumps(element, separators=(",", ":"), ensure_ascii=False)
        seen = set()
        a = a0
        while a <= a1:
            b = b0
            while b <= b1:
                key = block_of(a, b)
                if key not in seen:
                    seen.add(key)
                    waiting.setdefault(key, []).append(line)
                    held[0] += len(line)
                b += 1
            a += 1
        counts[element["type"]] += 1
        if held[0] > 200000000:
            flush()

    # First the relations (buildings and parks drawn as several outlines), to learn which ways they need.
    relations = []
    needed = set()
    for o in osmium.FileProcessor(path, osmium.osm.RELATION):
        tags = {t.k: t.v for t in o.tags}
        if not want_relation(tags):
            continue
        members = [(m.ref, m.role) for m in o.members if m.type == "w"]
        if not members:
            continue
        relations.append((tags, members))
        for ref, _ in members:
            needed.add(ref)

    member_shapes = {}
    for o in osmium.FileProcessor(path, osmium.osm.NODE | osmium.osm.WAY).with_locations():
        if o.is_node():
            if len(o.tags) == 0:
                continue
            tags = {t.k: t.v for t in o.tags}
            if want_node(tags) and o.location.valid():
                lat, lon = round(o.location.lat, 7), round(o.location.lon, 7)
                put({"type": "node", "lat": lat, "lon": lon, "tags": tags}, lat, lon, lat, lon)
        elif o.is_way():
            is_member = o.id in needed
            tags = {t.k: t.v for t in o.tags} if len(o.tags) else {}
            wanted = bool(tags) and want_way(tags)
            if ABROAD and tags.get("railway") in STATIONS and "name" in tags:
                # A station drawn as an outline: its middle stands for it, as a marked spot would.
                spots = [n.location for n in o.nodes if n.location.valid()]
                if spots:
                    lat = round(sum(p.lat for p in spots) / len(spots), 7)
                    lon = round(sum(p.lon for p in spots) / len(spots), 7)
                    put({"type": "node", "lat": lat, "lon": lon, "tags": tags}, lat, lon, lat, lon)
            if not (is_member or wanted):
                continue
            shape = [{"lat": round(n.location.lat, 7), "lon": round(n.location.lon, 7)} for n in o.nodes if n.location.valid()]
            if len(shape) < 2:
                continue
            if is_member:
                member_shapes[o.id] = shape
            if wanted and water and tags.get("natural") == "water" and "building" not in tags:
                # A dry lake or a wash is not drawn as water, and the big ones come from the water file.
                if tags.get("intermittent") == "yes" or tags.get("seasonal") == "yes" or big_water(shape):
                    wanted = False
            if wanted:
                lats = [p["lat"] for p in shape]
                lons = [p["lon"] for p in shape]
                put({"type": "way", "tags": tags, "geometry": shape}, min(lats), min(lons), max(lats), max(lons))

    for tags, members in relations:
        parts = []
        lats, lons = [], []
        for ref, role in members:
            shape = member_shapes.get(ref)
            if not shape:
                continue
            parts.append({"type": "way", "role": role, "geometry": shape})
            lats.extend(p["lat"] for p in shape)
            lons.extend(p["lon"] for p in shape)
        if parts:
            put({"type": "relation", "tags": tags, "members": parts}, min(lats), min(lons), max(lats), max(lons))

    if water:
        with open(water, encoding="utf-8") as f:
            for line in f:
                key, name, ring = line.rstrip("\n").split("\t")
                a, b = (int(v) for v in key.split("_"))
                if not (a_min <= a <= a_max and b_min <= b <= b_max):
                    continue
                tags = {"natural": "water"}
                if name:
                    tags["name"] = name
                lat, lon = (a + 0.5) * DEG, (b + 0.5) * DEG
                put({"type": "way", "tags": tags,
                     "geometry": [{"lat": p[0], "lon": p[1]} for p in json.loads(ring)]}, lat, lon, lat, lon)

    flush()
    # Each block becomes one answer in the map servers' own layout.
    for key in touched:
        part = part_name(key)
        with open(part, encoding="utf-8") as src, open(part[:-5] + ".json", "w", encoding="utf-8") as dst:
            dst.write('{"elements":[')
            first = True
            for line in src:
                line = line.rstrip("\n")
                if not line:
                    continue
                if not first:
                    dst.write(",")
                dst.write(line)
                first = False
            dst.write("]}")
        os.remove(part)
    # Blocks with nothing in them still count: their tiles are known to be empty land.
    made = 0
    a = a_min
    while a <= a_max:
        b = b_min
        while b <= b_max:
            name = os.path.join(out_dir, "%d_%d_%d.json" % (a, b, BLOCK))
            if not os.path.exists(name):
                with open(name, "w", encoding="utf-8") as dst:
                    dst.write('{"elements":[]}')
            made += 1
            b += BLOCK
        a += BLOCK
    print("blocks %d, nodes %d, ways %d, relations %d, tile rows %d to %d, tile columns %d to %d"
          % (made, counts["node"], counts["way"], counts["relation"], a_min, a_max, b_min, b_max))
    with open(os.path.join(out_dir, "range.txt"), "w") as f:
        f.write("%d %d %d %d\n" % (a_min, a_max, b_min, b_max))


if __name__ == "__main__":
    main()
