#!/usr/bin/env python3
"""Makes landmarks.json: the few places GracePath draws by hand in the 3D view.

  python3 -I make.py RAW_FOLDER OUT_JSON

RAW_FOLDER is what fetch.py wrote. Everything here is OpenStreetMap (ODbL), as given out by the
Overture Maps Foundation, except the lines marked "guess" below and in the README.
"""
import json, math, sys
import pyarrow.parquet as pq
from shapely import wkb
from shapely.geometry import Point, Polygon

RAW, OUT = sys.argv[1:3]

# One entry per place. `center` picks the fences, grass and paths within `reach` meters of it.
PLACES = [dict(
    # Name and address as a place search gave them. The free map has the fences but no name.
    name="Central Park Dog Park", address="10904 Base Line Rd",
    center=(34.1220842, -117.5687494), reach=130.0,
    # The free map marks the statue's spot (an artwork point, "Dog Statue"). Which way it
    # faces, how tall it is and how it looks are guesses until there is a photo.
    figure=dict(kind="dog", heading=135.0, tall=3.6),
)]


def meters(a, b):
    return math.hypot((a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])), (a[0] - b[0]) * 111320)


def flat(coords):
    out = []
    for lng, lat in coords:
        out += [round(lat * 1e6), round(lng * 1e6)]
    return out


def near(geom, place):
    c = geom.centroid
    return meters((c.y, c.x), place["center"]) <= place["reach"]


rows = lambda kind: pq.read_table(f"{RAW}/{kind}.parquet").to_pylist()
osm = lambda r: any(s.get("dataset") == "OpenStreetMap" for s in (r.get("sources") or []))
places = []
for place in PLACES:
    yards, grass, paths, statue = [], [], [], None
    for r in rows("infrastructure"):
        if not osm(r): continue
        g = wkb.loads(r["geometry"])
        if r["class"] == "fence" and g.geom_type == "LineString" and g.is_ring and near(g, place):
            yards.append(g)
        if r["class"] == "artwork" and g.geom_type == "Point" and near(g, place):
            statue = g
    for r in rows("land_use"):
        g = wkb.loads(r["geometry"])
        if osm(r) and r["class"] == "grass" and g.geom_type == "Polygon" and near(g, place) and any(Polygon(y).contains(g.centroid) for y in yards):
            grass.append(g)
    # The walks that touch the yards: sidewalks within a few meters of a fence.
    plaza = None
    for r in rows("segment"):
        g = wkb.loads(r["geometry"])
        if not osm(r) or r.get("class") != "footway" or r.get("subclass") != "sidewalk" or not near(g, place): continue
        if min(g.distance(y) for y in yards) * 111320 > 12: continue
        paths.append(g)
        # The small paved square between the yards comes as short pieces. The long one is the walk around.
        if g.length * 111320 < 100: plaza = g if plaza is None else plaza.union(g)
    yards.sort(key=lambda y: y.centroid.x)
    # Guess: one gate a yard, where its fence comes closest to the small paved square between the yards.
    gates = []
    for y in yards:
        best = min(y.coords, key=lambda c: plaza.distance(Point(c))) if plaza is not None else None
        if best is not None: gates += [round(best[1] * 1e6), round(best[0] * 1e6)]
    fig = None
    if statue is not None and place.get("figure"):
        fig = dict(place["figure"], at=[round(statue.y * 1e6), round(statue.x * 1e6)])
    places.append(dict(
        name=place["name"], address=place["address"],
        at=[round(place["center"][0] * 1e6), round(place["center"][1] * 1e6)],
        yards=[flat(y.coords) for y in yards], grass=[flat(g.exterior.coords) for g in grass],
        paths=[dict(w=2.0, p=flat(p.coords)) for p in paths], gates=gates, figure=fig))
    print(place["name"], "yards", len(yards), "grass", len(grass), "paths", len(paths), "gates", len(gates) // 2, "statue", statue is not None)

json.dump(dict(made="2026-12-29", source="OpenStreetMap contributors (ODbL), through the Overture Maps Foundation's release 2026-12-16.0",
               places=places), open(OUT, "w"), separators=(",", ":"))
