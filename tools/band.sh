#!/usr/bin/env bash
# Builds the area packs for one quarter-degree row: bash tools/band.sh <south> <state.osm.pbf> <area.poly> [water.tsv]
set -euo pipefail
SOUTH="$1"; STATE="$2"; POLY="$3"; WATER="${4:-}"
NORTH=$(python3 -c "print($SOUTH + 0.25)")
WEST=-124.5; EAST=-114.0

rm -rf work out && mkdir -p work/blocks out
echo "== tools $(date -u +%T)"
python3 -m venv work/venv
work/venv/bin/pip install --quiet osmium
swiftc --version

echo "== cut out the row $SOUTH to $NORTH $(date -u +%T)"
# A little extra on every side, so things that cross the row's edge are whole in it.
BOX=$(python3 -c "print('%s,%s,%s,%s' % ($WEST - 0.02, $SOUTH - 0.02, $EAST + 0.02, $NORTH + 0.02))")
osmium extract -b "$BOX" "$STATE" -o work/row.osm.pbf --overwrite
rm -f "$STATE"
ls -l work/row.osm.pbf

echo "== blocks $(date -u +%T)"
work/venv/bin/python tools/convert.py work/row.osm.pbf work/blocks "$SOUTH" "$WEST" "$NORTH" "$EAST" ${WATER:+"$WATER"}
du -sh work/blocks

echo "== the app's own reader $(date -u +%T)"
swiftc -O tools/reader/WorldModels.swift tools/reader/WorldParser.swift tools/main.swift -o work/packtool
./work/packtool work/blocks work/tiles.tsv
rm -rf work/blocks
ls -l work/tiles.tsv

echo "== can a copy of the app from before trees still read these $(date -u +%T)"
swiftc -O tools/oldread/WorldModels.swift tools/oldread/main.swift -o work/oldread
./work/oldread < work/tiles.tsv

echo "== area packs $(date -u +%T)"
work/venv/bin/python tools/build_cells.py work/tiles.tsv out "$POLY"
mv out/packs.json "out/list-$SOUTH.json"
ls out | wc -l
du -sh out
rm -rf work
echo "== done $(date -u +%T)"
