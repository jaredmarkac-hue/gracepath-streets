#!/usr/bin/env python3
"""Makes units.pack: where each apartment and mobile home space is, and the roads inside its complex.

  python3 -I build.py FOLDER_FROM_FETCH OUT.pack REPORT.txt

Needs pyarrow, numpy, shapely. The file is read by Waymaker/Units/UnitPack.swift.
"""
import collections
import datetime
import json
import math
import re
import struct
import sys
import zlib

import numpy as np
import pyarrow.parquet as pq
import shapely

SRC, OUT, REPORT = sys.argv[1:4]
CELL = 0.02            # degrees on a side, about 1.4 miles
MIN_UNITS = 3          # addresses with fewer numbers than this are left out
MIN_ROADS = 8          # ... and with fewer than this carry no inside roads
# Jails, prisons, police and military sites. Their street address is enough to get there, so
# their inside labels stay out. Checked against OpenStreetMap's outlines of such places for the
# box in the README: look again when the box grows. House number, street key, longitude, latitude.
STREET_ONLY = [("14901", "CENTRALAVE", -117.675, 33.983), ("900", "GILBERTST", -117.268, 34.130)]
REACH = 35.0           # meters from a unit to the road it is reached by
ALONG = 900.0          # meters of inside road followed from a complex at the most

LAT0 = 34.1
KX, KY = 111320 * math.cos(math.radians(LAT0)), 110930.0

# ---- words, the same rules as UnitWords.swift --------------------------------------------
SHORT = {"STREET": "ST", "AVENUE": "AVE", "AV": "AVE", "BOULEVARD": "BLVD", "DRIVE": "DR", "ROAD": "RD", "LANE": "LN",
         "ROUTE": "RTE", "PARKWAY": "PKWY", "PLACE": "PL", "COURT": "CT", "CIRCLE": "CIR", "TERRACE": "TER",
         "TRAIL": "TRL", "HIGHWAY": "HWY", "SQUARE": "SQ", "SAINT": "ST", "MOUNT": "MT", "FORT": "FT"}
SIDES = {"N", "S", "E", "W", "NE", "NW", "SE", "SW", "NORTH", "SOUTH", "EAST", "WEST"}
KINDS = {"UNIT", "APT", "AP", "APARTMENT", "SPC", "SP", "SPACE", "STE", "SUITE", "NUMBER", "NO", "TRLR", "LOT", "RM",
         "ROOM", "OTHER"}


def street_key(s):
    words = re.sub(r"[^A-Z0-9 ]", "", (s or "").upper()).split()
    left = [SHORT.get(w, w) for w in words if w not in SIDES]
    return "".join(left or words)


def unit_key(u):
    """"UNIT A-04" is "A4"; "BLDG 3" is "B:3". Empty when nothing is left."""
    t = u.upper().replace("#", " ").strip()
    words = t.split()
    building = bool(words) and words[0] in ("BLDG", "BUILDING")
    if words and (building or words[0] in KINDS):
        words = words[1:]
    k = re.sub(r"[^A-Z0-9/]", "", "".join(words))
    k = re.sub(r"(?<![0-9])0+(?=[0-9])", "", k)
    if not k:
        return ""
    return ("B:" if building else "") + k


# ---- the counties' points ----------------------------------------------------------------
def points_of(col):
    raw = col.combine_chunks()
    return np.array([struct.unpack("<dd", b.as_py()[-16:]) for b in raw])


a = pq.read_table(f"{SRC}/address.parquet")
every = points_of(a["geometry"]) * [KX, KY]
every_key = np.array([hash(((n or "").strip().upper(), street_key(s))) for n, s in zip(a["number"].to_pylist(), a["street"].to_pylist())])
every_tree = shapely.STRtree(shapely.points(every))
has = np.array([bool(u and u.strip() and n and s) for u, n, s in
                zip(a["unit"].to_pylist(), a["number"].to_pylist(), a["street"].to_pylist())])
a = a.filter(has)
XY = points_of(a["geometry"])
where = collections.Counter(s[0]["dataset"] for s in a["sources"].to_pylist())

byaddr = collections.defaultdict(list)
for i, (n, s, u) in enumerate(zip(a["number"].to_pylist(), a["street"].to_pylist(), a["unit"].to_pylist())):
    k = unit_key(u)
    if k:
        byaddr[(n.strip().upper(), street_key(s))].append((k, XY[i, 0], XY[i, 1]))


def clusters(rows):
    """The same number on the same street name in two towns is two places."""
    left = rows
    while left:
        x0, y0 = left[0][1], left[0][2]
        near = [r for r in left if math.hypot((r[1] - x0) * KX, (r[2] - y0) * KY) < 1200]
        far = [r for r in left if math.hypot((r[1] - x0) * KX, (r[2] - y0) * KY) >= 1200]
        yield near
        left = far


places = []
doubled = 0
for (n, s), rows in byaddr.items():
    for group in clusters(rows):
        spots = collections.defaultdict(list)
        for k, x, y in group:
            spots[k].append((x, y))
        keep = {}
        for k, pts in spots.items():
            x, y = np.mean([p[0] for p in pts]), np.mean([p[1] for p in pts])
            if max(math.hypot((p[0] - x) * KX, (p[1] - y) * KY) for p in pts) > 25:
                # Two spots a building apart share this number. Saying which would be a guess.
                keep["?" + k] = (x, y)
                doubled += 1
            else:
                keep[k] = (x, y)
        x, y = np.mean([p[0] for p in keep.values()]), np.mean([p[1] for p in keep.values()])
        if any((n, s) == (n_, s_) and math.hypot((x - x_) * KX, (y - y_) * KY) < 3000 for n_, s_, x_, y_ in STREET_ONLY):
            continue
        if sum(k[0] != "?" for k in keep) >= MIN_UNITS:
            places.append({"n": n, "s": s, "spots": keep})

# ---- roads -------------------------------------------------------------------------------
seg = pq.read_table(f"{SRC}/segment.parquet")
DRIVE = {"motorway", "trunk", "primary", "secondary", "tertiary", "residential", "living_street", "unclassified", "service"}
osm = np.array([k == "road" and c in DRIVE and s[0]["dataset"] == "OpenStreetMap" for k, c, s in
                zip(seg["subtype"].to_pylist(), seg["class"].to_pylist(), seg["sources"].to_pylist())])
seg = seg.filter(osm)
geom = shapely.from_wkb(np.array(seg["geometry"].to_pylist(), dtype=object))
geom = shapely.transform(geom, lambda p: np.c_[p[:, 0] * KX, p[:, 1] * KY])
long = shapely.length(geom)
klass = seg["class"].to_pylist()
name = [(v or {}).get("primary") for v in seg["names"].to_pylist()]
joins = seg["connectors"].to_pylist()


def rule(r):
    """(closed to cars, one way: 1 along the line, -1 against it, 0 both)."""
    closed, way = False, 0
    for x in r or []:
        when = x.get("when") or {}
        if x["access_type"] != "denied" or x.get("between"):
            continue
        modes = when.get("mode")
        if modes and not ({"motor_vehicle", "car", "vehicle"} & set(modes)):
            continue
        if any(when.get(k) for k in ("during", "using", "recognized", "vehicle")):
            continue
        h = when.get("heading")
        if h == "backward":
            way = 1
        elif h == "forward":
            way = -1
        else:
            closed = True
    return closed, way


rules = [rule(r) for r in seg["access_restrictions"].to_pylist()]
# A named "service" road is still an inside road: complexes name theirs.
service = [c == "service" for c in klass]
# Mobile home parks often have theirs mapped as plain small streets, so those are looked at one by one.
small = [c in ("residential", "living_street", "unclassified") for c in klass]

g = pq.read_table(f"{SRC}/infrastructure.parquet")
gxy = points_of(g["geometry"]) * [KX, KY]
gates = collections.defaultdict(list)       # road -> [(how far along, shut)]
tree = shapely.STRtree(geom)
pairs = tree.query(shapely.points(gxy), predicate="dwithin", distance=1.0)
tags = [dict(t or []) for t in g["source_tags"].to_pylist()]
for q, r in zip(*pairs):
    t = tags[q]
    shut = t.get("locked") == "yes" or t.get("access") in ("no", "emergency") or t.get("motor_vehicle") == "no"
    gates[r].append((shapely.line_locate_point(geom[r], shapely.Point(gxy[q])) / max(long[r], 0.01), shut))

touch = collections.defaultdict(list)       # joint -> roads
for r, js in enumerate(joins):
    for j in js:
        touch[j["connector_id"]].append(r)


def pieces(r):
    """A road cut at its joints: (from, to, points, gate)."""
    js = sorted(joins[r], key=lambda j: j["at"])
    for p, q in zip(js, js[1:]):
        if q["at"] - p["at"] <= 0:
            continue
        line = shapely.ops.substring(geom[r], p["at"], q["at"], normalized=True)
        here = [shut for at, shut in gates.get(r, []) if p["at"] - 1e-6 <= at <= q["at"] + 1e-6]
        yield p["connector_id"], q["connector_id"], np.asarray(line.coords), (2 if any(here) else 1 if here else 0)


import shapely.ops  # noqa: E402


def is_own(r, me, street):
    """A small street that only this complex's homes stand along."""
    if name[r] and street_key(name[r]) == street:
        return False
    near = every_tree.query(geom[r], predicate="dwithin", distance=30.0)
    return len(near) >= 3 and (every_key[near] == me).mean() >= 0.8


def inside_roads(pts, me, street):
    """The inside roads the units of one complex are reached by, out to the streets."""
    P = shapely.points(np.array(pts) * [KX, KY])
    hull = shapely.convex_hull(shapely.multipoints(P)).buffer(ALONG / 4)
    known = {}

    def inside(r):
        if r not in known:
            # A short street with no name is the throat between the real street and the gate.
            throat = small[r] and not name[r] and long[r] < 80
            known[r] = not rules[r][0] and (service[r] or throat or (small[r] and is_own(r, me, street)))
        return known[r]

    q, r = tree.query(P, predicate="dwithin", distance=REACH)
    start = {int(x) for x in np.unique(r) if inside(int(x))}
    todo, got = list(start), set(start)
    while todo:
        x = todo.pop()
        for j in joins[x]:
            around = touch[j["connector_id"]]
            if any(not service[y] and not inside(y) for y in around):
                continue            # a street: the way in is here
            for y in around:
                if y not in got and inside(y) and shapely.intersects(hull, geom[y]):
                    got.add(y)
                    todo.append(y)
    ids, nodes, edges, names, doors = {}, [], [], [], []

    def node(c, p):
        if c not in ids:
            ids[c] = len(nodes)
            nodes.append(p)
            out = [y for y in touch[c] if not service[y] and not inside(y)]
            if out:
                label = next((name[y] for y in out if name[y]), "")
                if label not in names:
                    names.append(label)
                doors.append([ids[c], names.index(label)])
        return ids[c]

    for x in sorted(got):
        for c1, c2, line, gate in pieces(x):
            # Marks: 1 has a gate, 2 has other addresses along it, so no unit is reached from it.
            if gate == 2:
                continue            # locked, or for fire trucks only
            line = shapely.simplify(shapely.LineString(line), 0.7)
            # A road over the back wall can be the closest one. It has the neighbors' homes along it.
            near = every_tree.query(line, predicate="dwithin", distance=28.0)
            own = len(near) > 0 and (every_key[near] == me).mean() >= 0.5
            line = np.asarray(line.coords)
            edges.append((node(c1, line[0]), node(c2, line[-1]), rules[x][1], gate + (0 if own else 2), line[1:-1]))
    return nodes, edges, names, doors


def e5(v):
    return int(round(v * 1e5))


cells = collections.defaultdict(list)
units = roads = 0
for p in places:
    keys = sorted(p["spots"])
    pts = [p["spots"][k] for k in keys]
    lat, lng = float(np.mean([q[1] for q in pts])), float(np.mean([q[0] for q in pts]))
    la, lo = e5(lat), e5(lng)
    rec = {"n": p["n"], "s": p["s"], "c": [la, lo], "u": ",".join(keys),
           "p": [v for q in pts for v in (e5(q[1]) - la, e5(q[0]) - lo)]}
    units += len(keys)
    if len(keys) >= MIN_ROADS:
        nodes, edges, names, doors = inside_roads(pts, hash((p["n"], p["s"])), p["s"])
        if edges and doors:
            at = lambda q: (e5(q[1] / KY) - la, e5(q[0] / KX) - lo)
            rec["v"] = [v for q in nodes for v in at(q)]
            rec["e"] = [[a_, b_, way, gate] + [v for q in mid for v in at(q)] for a_, b_, way, gate, mid in edges]
            rec["w"] = names
            rec["d"] = doors
            roads += len(edges)
    cells[f"{math.floor(lat / CELL)}_{math.floor(lng / CELL)}"].append(rec)


def squeeze(obj):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(json.dumps(obj, separators=(",", ":")).encode()) + c.flush()


keys, at, length, blobs, offset = [], [], [], [], 0
for k in sorted(cells):
    b = squeeze(cells[k])
    keys.append(k)
    at.append(offset)
    length.append(len(b))
    blobs.append(b)
    offset += len(b)
index = squeeze({"keys": keys, "at": at, "len": length, "made": datetime.date.today().isoformat()})
with open(OUT, "wb") as f:
    f.write(b"GPU1" + struct.pack("<I", len(index)) + index + b"".join(blobs))

size = 8 + len(index) + offset
lines = [f"addresses with {MIN_UNITS} or more numbers: {len(places)}",
         f"numbers with a spot: {units}", f"numbers that stand for two far apart spots, not used as exact: {doubled}",
         f"complexes with inside roads: {sum('e' in r for c in cells.values() for r in c)}, pieces of road: {roads}",
         f"gates on roads: {sum(len(v) for v in gates.values())}",
         f"file: {size / 1048576:.2f} MB", "points came from: " + ", ".join(f"{k} {v}" for k, v in where.most_common())]
open(REPORT, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
