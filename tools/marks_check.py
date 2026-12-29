#!/usr/bin/env python3
"""Holds a new set of street packs against the release it takes the place of, before anything is
published: python3 tools/marks_check.py <folder with the new packs> <today's release>
    python3 tools/marks_check.py all california-4

Stops with an error, so nothing after it runs, when
  - areas went missing, or the whole set grew or shrank more than it should
  - a square looked at lost streets, buildings, lights or anything else it has today
  - driveways take more than a tenth of what the squares weigh
  - the set has no bike lanes or no driveways at all
  - (California) one of the main streets around home got shorter, or the trail bridge over
    Victoria Park Ln, or the street under it, is gone"""
import collections
import json
import math
import os
import random
import struct
import sys
import urllib.request
import zlib

HOME = os.environ.get("STREETS_HOME", "https://github.com/jaredmarkac-hue/gracepath-streets/releases/download/")
MB = 1024.0 * 1024.0
# Squares always looked at: Rancho Cucamonga and Victoria Park, Ontario, Riverside, Los Angeles.
ALWAYS = {"california": ["136_-471", "136_-470", "136_-472", "135_-470", "136_-473"]}
BRIDGE = ("136_-471", "6824_-23506", "6824_-23507")
# The streets around home, each looked at by name in the two squares they run through.
HOME_STREETS = ("Foothill Blvd", "Haven Ave", "Base Line Rd", "Vineyard Ave", "Day Creek Blvd", "Victoria Park Ln", "Milliken Ave")
HOME_SQUARES = ("136_-471", "136_-470")
# A map changes a little from week to week, so a square may lose this share of a kind of thing.
MAY_LOSE = 0.03


def squeeze(raw):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(raw) + c.flush()


def read_pack(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"GPS1":
        sys.exit("not a pack: " + path)
    n = struct.unpack("<I", data[4:8])[0]
    index = json.loads(zlib.decompress(data[8:8 + n], -15))
    base = 8 + n
    return {k: json.loads(zlib.decompress(data[base + a:base + a + s], -15)) if s else None
            for k, a, s in zip(index["keys"], index["at"], index["len"])}


def fetch(release, name):
    folder = os.path.join("today", release)
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        for turn in range(4):
            try:
                urllib.request.urlretrieve(HOME + release + "/" + name, path)
                break
            except OSError as e:
                if turn == 3:
                    sys.exit("could not fetch today's %s %s: %s" % (release, name, e))
    return path


def meters(p):
    total = 0.0
    for i in range(0, len(p) - 2, 2):
        dy = (p[i + 2] - p[i]) * 0.11132
        dx = (p[i + 3] - p[i + 1]) * 0.11132 * math.cos(math.radians(p[i] / 1e6))
        total += math.hypot(dx, dy)
    return total


def tally(tiles):
    c, names = collections.Counter(), set()
    for t in tiles.values():
        if not t:
            continue
        c["buildings"] += len(t["buildings"])
        c["parks, water and lots"] += len(t["areas"])
        c["places"] += len(t.get("places") or [])
        c["trees"] += len(t.get("trees") or []) // 2
        c["foot bridges"] += len(t.get("overs") or [])
        for s in t.get("spots") or []:
            c[("lights", "stop signs", "cameras")[s["k"]]] += 1
        for r in t["roads"] + (t.get("tunnels") or []):
            c["street meters"] += int(meters(r["p"]))
            if r.get("lt"):
                c["meters with a lane count"] += int(meters(r["p"]))
            if r.get("ms"):
                c["meters with a speed limit"] += int(meters(r["p"]))
            if r.get("n"):
                names.add(r["n"])
        c["tunnels"] += len(t.get("tunnels") or [])
    return c, names


def main():
    folder, release = sys.argv[1], sys.argv[2]
    state = release.rsplit("-", 1)[0]
    new = {n[:-5]: os.path.getsize(os.path.join(folder, n)) for n in os.listdir(folder) if n.endswith(".pack")}
    with open(fetch(release, "packs.json")) as f:
        old = json.load(f)["packs"]
    wrong = []

    lost = sorted(set(old) - set(new))
    a, b = sum(old.values()), sum(new.values())
    print("%s: %d packs, %.1f MB today; %d packs, %.1f MB new, %+.1f%%" % (state, len(old), a / MB, len(new), b / MB, 100.0 * (b - a) / a))
    if len(lost) > max(3, len(old) // 50):
        wrong.append("%d areas went missing: %s" % (len(lost), " ".join(lost[:20])))
    if not 0.95 * a <= b <= 1.20 * a:
        wrong.append("the whole set went from %.1f to %.1f MB" % (a / MB, b / MB))

    # The squares looked at: the ones always looked at, the three biggest, and four picked by chance.
    both = sorted(set(old) & set(new))
    look = [n for n in ALWAYS.get(state, []) if n in old]
    look += sorted(both, key=old.get, reverse=True)[:3]
    look += random.Random(14).sample([n for n in both if old[n] > 100000] or both, k=min(4, len(both)))
    marks, whole, without = collections.Counter(), 0, 0
    for name in dict.fromkeys(look):
        if name not in new:
            wrong.append(name + " is missing")
            continue
        was, now = read_pack(fetch(release, name + ".pack")), read_pack(os.path.join(folder, name + ".pack"))
        gone = [k for k in was if k not in now]
        if gone:
            wrong.append("%s lost %d squares" % (name, len(gone)))
        (c0, n0), (c1, n1) = tally(was), tally(now)
        for kind, count in sorted(c0.items()):
            if count - c1[kind] > max(5, count * MAY_LOSE):
                # Lane counts and the rest may only grow, give or take a week of map edits.
                wrong.append("%s: %s went from %d to %d" % (name, kind, count, c1[kind]))
        missing = sorted(n0 - n1)
        if len(missing) > max(3, len(n0) * MAY_LOSE):
            wrong.append("%s lost %d of %d street names: %s" % (name, len(missing), len(n0), ", ".join(missing[:8])))
        if state == "california" and name in HOME_SQUARES:
            for street in HOME_STREETS:
                long0, long1 = (sum(meters(r["p"]) for t in side.values() if t for r in t["roads"] + (t.get("tunnels") or []) if r.get("n") == street)
                                for side in (was, now))
                if long1 < 0.95 * long0:
                    wrong.append("%s: %s went from %.1f to %.1f km" % (name, street, long0 / 1000, long1 / 1000))
        here = collections.Counter()
        for t in now.values():
            if not t:
                continue
            for r in t["roads"]:
                if r.get("kl") or r.get("kr"):
                    here["bike lane meters"] += int(meters(r["p"]))
            here["parking structures"] += sum(1 for x in t["buildings"] if x.get("t") == 12)
            here["driveways"] += len(t.get("drives") or [])
            raw = json.dumps(t, separators=(",", ":"), ensure_ascii=False).encode()
            whole += len(squeeze(raw))
            if t.get("drives"):
                raw = json.dumps({k: v for k, v in t.items() if k != "drives"}, separators=(",", ":"), ensure_ascii=False).encode()
            without += len(squeeze(raw))
        marks.update(here)
        print("%s: %.2f to %.2f MB, streets %d to %d km, names %d to %d, buildings %d to %d; bike lanes %.1f km, parking structures %d, driveways %d" % (
            name, old[name] / MB, new[name] / MB, c0["street meters"] // 1000, c1["street meters"] // 1000, len(n0), len(n1),
            c0["buildings"], c1["buildings"], here["bike lane meters"] / 1000.0, here["parking structures"], here["driveways"]))
        if name == BRIDGE[0]:
            bridge, street = (now.get(k) or {} for k in BRIDGE[1:])
            under = [r for r in street.get("tunnels") or [] if r.get("n") == "Victoria Park Ln"]
            stands = bool(bridge.get("overs")) and len(under) >= 2
            print("the trail bridge over Victoria Park Ln: " + ("still there, with the street under it" if stands else "GONE"))
            if not stands:
                wrong.append("the trail bridge over Victoria Park Ln is gone")
    share = 100.0 * (whole - without) / max(1, whole)
    print("driveways weigh %.1f%% of the squares looked at" % share)
    if share > 10:
        wrong.append("driveways weigh %.1f%%, more than a tenth: thin them" % share)
    for kind in ("bike lane meters", "driveways"):
        if not marks[kind]:
            wrong.append("no %s anywhere in the squares looked at" % kind)
    if wrong:
        print("NOT READY, %d things wrong:" % len(wrong))
        for line in wrong:
            print("  " + line)
        sys.exit(1)
    print("READY: %s can take the place of %s" % (state, release))


if __name__ == "__main__":
    main()
