#!/usr/bin/env bash
# Builds the area packs for one half-degree band: bash tools/band.sh <south> <band.osm.pbf> <area.poly>
set -euo pipefail
SOUTH="$1"; PBF="$2"; POLY="$3"
NORTH=$(python3 -c "print($SOUTH + 0.5)")
WEST=-124.5; EAST=-114.0

rm -rf work out && mkdir -p work/blocks out
echo "== tools"
python3 -m venv work/venv
work/venv/bin/pip install --quiet osmium
swiftc --version

echo "== blocks for $SOUTH to $NORTH"
ls -l "$PBF"
work/venv/bin/python tools/convert.py "$PBF" work/blocks "$SOUTH" "$WEST" "$NORTH" "$EAST"
du -sh work/blocks

echo "== the app's own reader"
swiftc -O tools/reader/WorldModels.swift tools/reader/WorldParser.swift tools/main.swift -o work/packtool
./work/packtool work/blocks work/tiles.tsv
rm -rf work/blocks
ls -l work/tiles.tsv

echo "== area packs"
work/venv/bin/python tools/build_cells.py work/tiles.tsv out "$POLY"
mv out/packs.json "out/list-$SOUTH.json"
ls out | wc -l
du -sh out
rm -rf work
