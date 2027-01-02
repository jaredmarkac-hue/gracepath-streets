#!/usr/bin/env bash
# Publishes one set: bash tools/publish_asia.sh <set>
# Its line in publish-asia.txt says which build run its packs come from, and any areas to leave out.
set -euo pipefail
printf 'Street packs for the GracePath app, one per quarter degree.\n\nMap data from OpenStreetMap contributors, under the Open Database License (ODbL). The sea comes from the coastline worked out by osmdata.openstreetmap.de.\n' > notes.md
grep "^$1 " publish-asia.txt | while read -r SET RUN OUT; do
  [ -n "$SET" ] || continue
  TAG="$SET-1"
  if curl -sSL --fail -o /dev/null "https://github.com/$GITHUB_REPOSITORY/releases/download/$TAG/packs.json"; then
    echo "$TAG is already published, nothing to do"; continue
  fi
  rm -rf got all && mkdir -p all
  gh run download "$RUN" --pattern "packs-$SET-*" --dir got < /dev/null
  for part in got/*; do cp -r "$part"/. all/; done
  rm -rf got
  for a in $OUT; do rm "all/$SET/$a.pack"; done
  # The list that was checked, kept on this branch: every pack in it has to be here, at its size.
  python3 tools/west_ready.py "all/$SET" "checked/$SET/packs.json" > want.txt
  # What each pack should be, letter for letter, for reading them back afterwards.
  (cd "all/$SET" && sha256sum *.pack) | sed "s|^|SHA $SET |"
  sha256sum "checked/$SET/packs.json" | sed "s|checked/.*|packs.json|; s|^|SHA $SET |"
  TITLE=$(python3 -c "print('$SET'.replace('-', ' ').title())")
  gh release view "$TAG" >/dev/null 2>&1 < /dev/null || gh release create "$TAG" --title "$TITLE streets 1" --notes-file notes.md --latest=false --target "$GITHUB_SHA" < /dev/null
  send() { for try in 1 2 3 4 5; do gh release upload "$TAG" --clobber "$@" < /dev/null && return 0; sleep $((try * 30)); done; return 1; }
  up() { gh release view "$TAG" --json assets --jq '.assets[] | select(.state == "uploaded") | "\(.name) \(.size)"' < /dev/null | sort; }
  up > have.txt
  sort want.txt | comm -23 - have.txt | cut -d' ' -f1 | sed "s|^|all/$SET/|" > todo.txt
  echo "$TAG: $(wc -l < want.txt) packs, $(wc -l < todo.txt) to send"
  while mapfile -t -n 25 group <&3 && ((${#group[@]})); do send "${group[@]}"; done 3< todo.txt
  up > have.txt
  test -z "$(sort want.txt | comm -23 - have.txt)" || { echo "some packs did not arrive"; exit 1; }
  # The list goes last: the app looks for nothing until it is there.
  send "checked/$SET/packs.json"
  echo "$TAG is up: $(up | wc -l) files"
done
