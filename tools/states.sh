#!/usr/bin/env bash
# Builds the Arizona, Nevada and Utah area packs for some quarter-degree rows:
# bash tools/states.sh <region folder> <row number>...   (row 137 is 34.25 to 34.50 north)
set -euo pipefail
REGION="$1"; shift
rm -rf work out && mkdir -p work out
echo "== tools $(date -u +%T)"
python3 -m venv work/venv
work/venv/bin/pip install --quiet osmium shapely numpy
swiftc -O tools/reader/WorldModels.swift tools/reader/WorldParser.swift tools/main.swift -o work/packtool

for ROW in "$@"; do
  read -r SOUTH NORTH WEST EAST < <(python3 - "$REGION/plan.json" "$ROW" <<'P'
import json, sys
row = int(sys.argv[2])
low, high = json.load(open(sys.argv[1]))["rows"][str(row)]
print(row * 0.25, row * 0.25 + 0.25, low * 0.25, high * 0.25 + 0.25)
P
)
  echo "== row $ROW: $SOUTH to $NORTH, $WEST to $EAST $(date -u +%T)"
  # A little extra on every side, so things that cross the row's edge are whole in it.
  BOX=$(python3 -c "print('%s,%s,%s,%s' % ($WEST - 0.02, $SOUTH - 0.02, $EAST + 0.02, $NORTH + 0.02))")
  osmium extract -b "$BOX" "$REGION/region.osm.pbf" -o work/row.osm.pbf --overwrite --no-progress
  mkdir -p work/blocks
  work/venv/bin/python tools/convert.py work/row.osm.pbf work/blocks "$SOUTH" "$WEST" "$NORTH" "$EAST" "$REGION/water.tsv"
  ./work/packtool work/blocks work/tiles.tsv
  work/venv/bin/python tools/states_cells.py work/tiles.tsv work/row "$REGION/plan.json" "$REGION"
  for STATE in $(ls work/row); do
    mkdir -p "out/$STATE"
    mv "work/row/$STATE/packs.json" "out/$STATE/list-$ROW.json"
    mv work/row/"$STATE"/*.pack "out/$STATE/" 2>/dev/null || true
  done
  rm -rf work/blocks work/row work/tiles.tsv work/row.osm.pbf
done
du -sh out/*
echo "== done $(date -u +%T)"
