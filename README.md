# GracePath street packs

Street data the GracePath app fetches as you drive, so its 3D World view can draw streets,
buildings and place names without waiting on a map server.

- One pack per quarter degree of the map, named for its south-west corner, plus `packs.json`,
  the list of packs and their sizes. They are published under Releases.
- `tools/` holds the scripts that build the packs from an OpenStreetMap extract.
- A pack carries streets, buildings, parks, water, places, traffic lights and stop signs. From the
  next build it also carries the trees and tree rows the map marks, foot and trail bridges that
  cross over streets, and roads the map marks as tunnels. Tunnels sit in a list of their own in
  each tile, so a copy of the app from before tunnels reads the same streets as before.

## Where the data comes from

Map data from [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, made
available under the Open Database License (ODbL). The packs are a database made from it and
are offered under the same license. Extracts are downloaded from Geofabrik.
