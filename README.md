# GracePath street packs

Street data the GracePath app fetches as you drive, so its 3D World view can draw streets,
buildings and place names without waiting on a map server.

- One pack per quarter degree of the map, named for its south-west corner, plus `packs.json`,
  the list of packs and their sizes. They are published under Releases: `california-1` for
  copies of the app up to December 2026, `california-2` for later ones.
- Arizona, Nevada and Utah have releases of their own (`arizona-1`, `nevada-1`, `utah-1`) once they
  are published. An area on a state line is whole there, both sides of it, and its big lakes and
  rivers are cut to the app's tiles so they draw.
- Oregon, Washington, Idaho, Montana, Wyoming, Colorado and New Mexico have releases of their own
  (`oregon-1` and so on) once they are published, made the same way. Their areas on a line with
  Arizona, Nevada, Utah or California hold both sides, so the app looks at them first. The ocean
  and Puget Sound are in them too, from the coastline.
- `california-5` and the other states' second sets (`arizona-2` and so on) also carry bike lanes,
  driveways (in a list of their own, `drives`) and a mark on parking structures. The sets before
  them stay as they were, for copies of the app that read those.
- Japan and Thailand have releases of their own (`japan-tokyo-1`, `thailand-bangkok-1` and so on) once
  they are published. They carry what is different there in fields of their own: limits in km/h
  (`mk`), names in the country's own script (`nl`), route numbers (`rf`), railways, stations and
  level crossings. The packs of the United States have none of these and are made as before.
- `tools/` holds the scripts that build the packs from an OpenStreetMap extract.
- A pack carries streets, buildings, parks, water, places, traffic lights and stop signs. In
  `california-2` it also carries the trees and tree rows the map marks, foot and trail bridges,
  and roads the map marks as tunnels. Tunnels sit in a list of their own in each tile.

## Where the data comes from

Map data from [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, made
available under the Open Database License (ODbL). The packs are a database made from it and
are offered under the same license. Extracts are downloaded from Geofabrik (Japan's from geo2day.com), and the sea from
osmdata.openstreetmap.de, which works it out from OpenStreetMap's coastline.
