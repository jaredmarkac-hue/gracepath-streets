#!/usr/bin/env python3
"""Counts how the free map writes things in a new country, before the reader is taught to read it:
python3 tools/survey.py <extract.osm.pbf> <title>"""
import collections
import sys

import osmium

ROADS = set("motorway trunk primary secondary tertiary unclassified residential living_street service "
            "motorway_link trunk_link primary_link secondary_link tertiary_link".split())
C = collections.defaultdict(collections.Counter)
names = collections.Counter()
keys = collections.Counter()
for o in osmium.FileProcessor(sys.argv[1]):
    if len(o.tags) == 0:
        continue
    t = {x.k: x.v for x in o.tags}
    kind = None
    if o.is_way() and t.get("highway") in ROADS:
        kind = "road"
        h = t["highway"]
        C["road kinds"][h] += 1
        C["oneway"][t.get("oneway", "-")] += 1
        if h not in ("service",):
            m = t.get("maxspeed", "-")
            C["maxspeed"][m] += 1
            C["lanes on " + h][t.get("lanes", "-")] += 1
        C["width"]["has width" if "width" in t else "yh:WIDTH " + t["yh:WIDTH"] if "yh:WIDTH" in t else "-"] += 1
        if t.get("bridge", "no") != "no":
            C["bridge layer"]["%s %s" % (h if h in ("motorway", "trunk") else "other", t.get("layer", "-"))] += 1
        if "tunnel" in t:
            C["tunnel"][t["tunnel"]] += 1
        for k in t:
            if k.startswith("turn:lanes") or k.startswith("cycleway") or k.startswith("destination") or k.startswith("parking"):
                keys[k] += 1
        if h == "motorway":
            C["motorway ref / name / en"]["%s / %s / %s" % (t.get("ref"), t.get("name"), t.get("name:en"))] += 1
    elif "building" in t and not o.is_node():
        kind = "building"
        C["building"][t["building"]] += 1
        C["building height"]["height" if "height" in t else "levels" if "building:levels" in t else "-"] += 1
    elif "railway" in t:
        kind = "rail " + ("node" if o.is_node() else "way")
        C[kind][t["railway"]] += 1
        if o.is_way():
            C["rail tunnel/bridge"]["%s %s" % (t["railway"], "tunnel" if "tunnel" in t else "bridge" if "bridge" in t else "ground")] += 1
            C["rail service"][t.get("service", "-")] += 1
    elif t.get("highway") in ("traffic_signals", "stop", "speed_camera") and o.is_node():
        kind = t["highway"]
    elif any(k in t for k in ("amenity", "shop", "tourism", "leisure", "natural")):
        kind = "place " + ("node" if o.is_node() else "way")
    if kind:
        names[kind, "all"] += 1
        if "name" in t:
            names[kind, "name"] += 1
            if "name:en" in t:
                names[kind, "en"] += 1
            else:
                other = [k for k in ("name:ja_rm", "name:ja-Latn", "name:th-Latn", "int_name", "name:ja-Hira", "name:ja_kana", "name:ja-Hrkt") if k in t]
                latin = all(ord(c) < 0x250 for c in t["name"])
                names[kind, "latin name" if latin else other[0] if other else "local only"] += 1
                if not latin and not other:
                    C["local only " + kind.split()[0]][t["name"]] += 1
print("SURVEY", sys.argv[2])
for (k, what), n in sorted(names.items()):
    print("  %s, %s: %d" % (k, what, n))
for k, c in sorted(C.items()):
    print("  %s (%d): %s" % (k, sum(c.values()), "; ".join("%s=%d" % v for v in c.most_common(28))))
print("  other keys:", "; ".join("%s=%d" % v for v in keys.most_common(45)))
