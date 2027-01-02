#!/usr/bin/env python3
"""Cuts the big lakes and rivers to the app's tiles, one line per piece: tile, name, outline.
python3 tools/water.py <water.osm.pbf> <water.tsv> <south> <west> <north> <east>

The app keeps an outline whole in one tile, so a lake drawn as several outlines, or one miles
long, would be left out or show up all at once from far away. Dry lakes and washes are skipped."""
import json
import math
import os
import sys

import osmium
import shapely

from convert import DEG

FULL = 5    # a wide lake says its name once every this many tiles, not on every one


def pieces_of(shape):
    """The plain polygons in a shape, islands cut around: a tile's outline can't have a hole in it."""
    todo, out = [(shape, 0)], []
    while todo:
        s, depth = todo.pop()
        if s.is_empty:
            continue
        if s.geom_type != "Polygon":
            todo.extend((g, depth) for g in getattr(s, "geoms", []))
            continue
        if not s.interiors or depth > 12:
            out.append(s)
            continue
        x = s.interiors[0].centroid.x if depth % 2 == 0 else None
        y = s.interiors[0].centroid.y
        w, so, e, n = s.bounds
        halves = [(w, so, x, n), (x, so, e, n)] if x is not None else [(w, so, e, y), (w, y, e, n)]
        todo.extend((clip(s, *h), depth + 1) for h in halves)
    return out


def clip(shape, w, s, e, n):
    if e <= w or n <= s:
        return shapely.Polygon()
    try:
        return shapely.clip_by_rect(shape, w, s, e, n)
    except shapely.errors.GEOSException:
        return shapely.make_valid(shape).intersection(shapely.box(w, s, e, n))


def cut(shape, a0, b0, a1, b1, found):
    """Halves the shape down to single tiles. Collects (tile, piece, is it all water)."""
    if shape.is_empty or shape.area == 0:
        return
    box = shapely.box(b0 * DEG, a0 * DEG, b1 * DEG, a1 * DEG)
    if shape.area >= box.area * (1 - 1e-9):
        for a in range(a0, a1):
            for b in range(b0, b1):
                found.append((a, b, shapely.box(b * DEG, a * DEG, (b + 1) * DEG, (a + 1) * DEG), True))
        return
    if a1 - a0 == 1 and b1 - b0 == 1:
        found.extend((a0, b0, p, False) for p in pieces_of(shape))
        return
    if a1 - a0 >= b1 - b0:
        m = (a0 + a1) // 2
        halves = [(a0, b0, m, b1), (m, b0, a1, b1)]
    else:
        m = (b0 + b1) // 2
        halves = [(a0, b0, a1, m), (a0, m, a1, b1)]
    for h in halves:
        cut(clip(shape, h[1] * DEG, h[0] * DEG, h[3] * DEG, h[2] * DEG), *h, found)


def main():
    path, out_path = sys.argv[1], sys.argv[2]
    south, west, north, east = (float(v) for v in sys.argv[3:7])
    region = (math.floor(south / DEG), math.floor(west / DEG), math.ceil(north / DEG), math.ceil(east / DEG))
    make = osmium.geom.WKBFactory()
    lakes = lines = dry = bad = 0
    biggest = []
    with open(out_path, "w", encoding="utf-8") as out:

        def emit(a, b, poly, name):
            nonlocal lines
            # Six decimals, as the app keeps, and nothing smaller than a parking space.
            ring = [[round(y, 6), round(x, 6)] for x, y in poly.exterior.coords]
            if poly.area * 111320 * 111320 * math.cos(math.radians(a * DEG)) < 15 or len(ring) < 4:
                return False
            out.write("%d_%d\t%s\t%s\n" % (a, b, name, json.dumps(ring, separators=(",", ":"))))
            lines += 1
            return True

        for o in osmium.FileProcessor(path).with_areas():
            if not o.is_area() or o.tags.get("natural") != "water":
                continue
            if o.tags.get("intermittent") == "yes" or o.tags.get("seasonal") == "yes":
                dry += 1
                continue
            try:
                shape = shapely.from_wkb(bytes.fromhex(make.create_multipolygon(o)))
            except (RuntimeError, shapely.errors.GEOSException):
                bad += 1
                continue
            w, s, e, n = shape.bounds
            if o.from_way() and e - w <= 2 * DEG and n - s <= 2 * DEG:
                points = sum(len(g.exterior.coords) for g in shape.geoms)
                if points <= 1000:
                    continue   # small enough for the app's reader as it is
            # About a meter: finer than anyone sees from a car, and far fewer points.
            shape = shape.simplify(0.00001)
            if not shape.is_valid:
                shape = shapely.make_valid(shape)
            a0, b0 = max(region[0], math.floor(s / DEG)), max(region[1], math.floor(w / DEG))
            a1, b1 = min(region[2], math.floor(n / DEG) + 1), min(region[3], math.floor(e / DEG) + 1)
            if a1 <= a0 or b1 <= b0:
                continue
            found = []
            cut(clip(shape, b0 * DEG, a0 * DEG, b1 * DEG, a1 * DEG), a0, b0, a1, b1, found)
            if not found:
                continue
            # Abroad the water says its English name when the map has one.
            english = o.tags.get("name:en") if os.environ.get("STREETS_ABROAD") == "1" else None
            name = (english or o.tags.get("name") or "").replace("\t", " ").replace("\n", " ").strip()
            best = max(range(len(found)), key=lambda i: found[i][2].area)
            for i, (a, b, poly, full) in enumerate(found):
                says = i == best or (full and a % FULL == 0 and b % FULL == 0)
                emit(a, b, poly, name if says else "")
            lakes += 1
            if name:
                biggest.append((len(found), name))
    print("lakes and rivers cut to tiles: %d, pieces %d, dry ones left out %d, unreadable %d" % (lakes, lines, dry, bad))
    print("biggest: " + ", ".join("%s (%d)" % (n, c) for c, n in sorted(biggest, reverse=True)[:25]))


if __name__ == "__main__":
    main()
