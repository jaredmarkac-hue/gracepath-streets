#!/usr/bin/env bash
# Builds one set's area packs for a share of its quarter-degree rows:
# bash tools/asia.sh <region folder> <country> <set> <share> <of how many shares>
# The region folder holds plan.json, the .poly outlines, and the set's streets and water.
set -euo pipefail
REGION="$1"; COUNTRY="$2"; SET="$3"; SHARE="$4"; SHARES="$5"
export STREETS_ABROAD=1
rm -rf work out && mkdir -p work "out/$SET"
echo "== $SET share $SHARE of $SHARES, tools $(date -u +%T)"
python3 -m venv work/venv
work/venv/bin/pip install --quiet osmium shapely numpy
swiftc -O tools/reader/*.swift tools/main.swift -o work/packtool 2>work/swift.log || { cat work/swift.log; exit 1; }
ROWS=$(python3 - "$REGION/plan.json" "$SET" "$SHARE" "$SHARES" <<'P'
import json, sys
rows = json.load(open(sys.argv[1]))["state_rows"][sys.argv[2]]
for r in sorted(rows, key=int)[int(sys.argv[3])::int(sys.argv[4])]:
    low, high = rows[r]
    print(r, int(r) * 0.25, int(r) * 0.25 + 0.25, low * 0.25, high * 0.25 + 0.25, sep=",")
P
)
for LINE in $ROWS; do
  IFS=, read -r ROW SOUTH NORTH WEST EAST <<< "$LINE"
  echo "== row $ROW: $SOUTH to $NORTH, $WEST to $EAST $(date -u +%T)"
  # A little extra on every side, so things that cross the row's edge are whole in it.
  BOX=$(python3 -c "print('%s,%s,%s,%s' % ($WEST - 0.02, $SOUTH - 0.02, $EAST + 0.02, $NORTH + 0.02))")
  osmium extract -b "$BOX" "$REGION/$SET/streets.osm.pbf" -o work/row.osm.pbf --overwrite --no-progress
  mkdir -p work/blocks
  work/venv/bin/python tools/convert.py work/row.osm.pbf work/blocks "$SOUTH" "$WEST" "$NORTH" "$EAST" "$REGION/$SET/water.tsv"
  ./work/packtool work/blocks work/tiles.tsv
  rm -rf work/blocks
  work/venv/bin/python tools/asia_cells.py work/tiles.tsv work/row "$REGION/plan.json" "$REGION" "$COUNTRY" "$SET"
  mv work/row/packs.json "out/$SET/list-$ROW.json"
  mv work/row/*.pack "out/$SET/" 2>/dev/null || true
  rm -rf work/row work/tiles.tsv work/row.osm.pbf
done
du -sh out/*
echo "== done $(date -u +%T)"
