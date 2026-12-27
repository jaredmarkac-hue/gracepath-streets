#!/usr/bin/env bash
# Builds one western state's area packs for a share of its quarter-degree rows:
# bash tools/west.sh <region folder> <state> <share> <of how many shares>
# The region folder holds plan.json, the .poly outlines, and the state's streets and water.
set -euo pipefail
REGION="$1"; STATE="$2"; SHARE="$3"; SHARES="$4"
export STREET_SET=west
rm -rf work out && mkdir -p work "out/$STATE"
echo "== $STATE share $SHARE of $SHARES, tools $(date -u +%T)"
python3 -m venv work/venv
work/venv/bin/pip install --quiet osmium shapely numpy
swiftc -O tools/reader/WorldModels.swift tools/reader/WorldParser.swift tools/main.swift -o work/packtool 2>/dev/null
ROWS=$(python3 - "$REGION/plan.json" "$STATE" "$SHARE" "$SHARES" <<'P'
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
  osmium extract -b "$BOX" "$REGION/$STATE/streets.osm.pbf" -o work/row.osm.pbf --overwrite --no-progress
  mkdir -p work/blocks
  work/venv/bin/python tools/convert.py work/row.osm.pbf work/blocks "$SOUTH" "$WEST" "$NORTH" "$EAST" "$REGION/$STATE/water.tsv"
  ./work/packtool work/blocks work/tiles.tsv
  # Only this state's areas are kept: the ones next door come with the state that owns them.
  work/venv/bin/python tools/states_cells.py work/tiles.tsv work/row "$REGION/plan.json" "$REGION" "$STATE"
  mv "work/row/$STATE/packs.json" "out/$STATE/list-$ROW.json"
  mv work/row/"$STATE"/*.pack "out/$STATE/" 2>/dev/null || true
  rm -rf work/blocks work/row work/tiles.tsv work/row.osm.pbf
done
du -sh out/*
echo "== done $(date -u +%T)"
