# Places drawn by hand

`landmarks.json` holds a few places that the GracePath app draws in its 3D World view from
their own shapes: fences, grass, walks and one figure. The app carries this same file. The
street packs keep no fences, dog parks or walks, so these places sit in a file of their own.

It holds map shapes, a name and a street address. Nothing about anyone, and nothing from
anyone's use of the app.

## What is in it

One place so far: the dog park in Central Park, Rancho Cucamonga, California, on the north side
of Base Line Rd just west of where Spruce Ave ends.

Taken from the map:

- the three fenced yards (closed fence lines)
- the grass patch inside each yard
- the walks beside the fences
- the spot of the dog statue (a point the map marks as artwork)

Guesses, because the map does not say:

- the gates: one per yard, at the fence corner nearest the small paved square
- the bare ground inside the fences
- the statue's size (3.6 m tall) and the way it faces
- how the statue looks: the app draws a simple block dog of its own design, not a copy of
  the sculpture

The name and street address are from a public listing of the park, not from the map.

## Inside the file

JSON. `made`, `source`, and `places`. Each place has:

- `name`, `address`, and `at`: its middle. Every point is latitude then longitude, times 1,000,000.
- `yards`: fence lines, each a closed ring of points.
- `grass`: patches of grass, each a ring of points.
- `paths`: walks, each with `w` (width in meters) and `p` (its points).
- `gates`: points on the fences.
- `figure`: `kind`, `at`, `heading` (compass degrees it faces) and `tall` (meters).

## Make it again

    python3 -m pip install pyarrow shapely
    mkdir /tmp/landmarks
    python3 -I fetch.py /tmp/landmarks 34.1175 -117.5745 34.1275 -117.5625
    python3 -I make.py /tmp/landmarks landmarks.json

No account and no key. The four numbers are south, west, north, east. Places are listed at the
top of `make.py`.

## Where the data comes from, and the license

© [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, under the
[Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) (ODbL), read from the
Overture Maps Foundation's release 2026-12-16.0 (overturemaps.org). Only what that release marks
as OpenStreetMap's is used. `landmarks.json` is made from it and is offered under the same license.
