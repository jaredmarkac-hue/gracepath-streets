# GracePath street packs

Street data the GracePath app fetches as you drive, so its 3D World view can draw streets,
buildings and place names without waiting on a map server.

- One pack per quarter degree of the map, named for its south-west corner, plus `packs.json`,
  the list of packs and their sizes. They are published under Releases.
- `tools/` holds the scripts that build the packs from an OpenStreetMap extract.

## Where the data comes from

Map data from [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, made
available under the Open Database License (ODbL). The packs are a database made from it and
are offered under the same license. Extracts are downloaded from Geofabrik.
