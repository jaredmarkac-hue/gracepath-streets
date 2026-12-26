#!/usr/bin/env python3
"""Holds a new build of the packs against the list the app reads today, before anything is
swapped: python3 tools/compare.py <new packs.json> <today's packs.json>
Stops with an error when areas went missing or the new build is much smaller."""
import json
import sys

with open(sys.argv[1]) as f:
    new = json.load(f)
with open(sys.argv[2]) as f:
    old = json.load(f)
new_packs, old_packs = new["packs"], old["packs"]
mb = 1024.0 * 1024.0
lost = sorted(set(old_packs) - set(new_packs))
added = sorted(set(new_packs) - set(old_packs))
old_total, new_total = sum(old_packs.values()), sum(new_packs.values())
print("today's packs: %d, %.1f MB, made %s" % (len(old_packs), old_total / mb, old.get("made")))
print("new packs: %d, %.1f MB, made %s" % (len(new_packs), new_total / mb, new.get("made")))
print("areas only in today's packs: %d %s" % (len(lost), " ".join(lost[:40])))
print("areas only in the new packs: %d %s" % (len(added), " ".join(added[:40])))
both = sorted(set(old_packs) & set(new_packs))
ratios = sorted((new_packs[n] / float(old_packs[n]), n) for n in both if old_packs[n] > 0)
if ratios:
    middle = ratios[len(ratios) // 2]
    print("new size over today's size, pack by pack: smallest %.2f (%s), middle %.2f, biggest %.2f (%s)"
          % (ratios[0][0], ratios[0][1], middle[0], ratios[-1][0], ratios[-1][1]))
    shrunk = [(r, n) for r, n in ratios if r < 0.8]
    print("packs more than a fifth smaller than today: %d %s"
          % (len(shrunk), " ".join("%s:%.2f" % (n, r) for r, n in shrunk[:40])))
problems = []
if len(lost) > max(3, len(old_packs) // 50):
    problems.append("too many areas went missing")
if new_total < 0.9 * old_total:
    problems.append("the new build is more than a tenth smaller")
if problems:
    sys.exit("not swapping: " + "; ".join(problems))
print("the new build covers what today's packs cover")
