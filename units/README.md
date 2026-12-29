# Unit spots: apartments and mobile home spaces

`units.pack` says where apartment, building and space numbers are, and holds the roads and gates
inside each complex. The GracePath app carries this same file and reads it on the phone. It covers
the Inland Empire and its edges, from 33.65 to 34.65 north and 117.85 to 116.85 west.

It holds addresses, unit numbers, spots, roads and gates. No names of residents, and nothing
from anyone's use of the app.

Left out on purpose: the inside labels of jails, prisons, police and military sites.

## Make it again

    python3 -m pip install pyarrow numpy shapely
    mkdir /tmp/units
    python3 -I fetch.py /tmp/units 33.65 -117.85 34.65 -116.85
    python3 -I build.py /tmp/units units.pack report.txt

About a minute. No account and no key. The four numbers are south, west, north, east.

## Inside the file

`GPU1`, a 4 byte length, then a deflated JSON index (`keys`, `at`, `len`, `made`), then one
deflated JSON list for each cell of 0.02 degrees. One entry is one address:

- `n`, `s`: house number and shortened street name. `c`: middle, in 1/100,000 degrees.
- `u`: the unit numbers, with commas. `B:3` is building 3. `?` means the lists disagree on the spot.
- `p`: each unit's spot, as steps from `c`.
- `v`, `e`: points and pieces of the inside roads (from, to, one way, marks, points between).
- `w`, `d`: street names, and the points where the inside roads meet them.

## Where the data comes from, and the license

- **Roads and gates:** © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors,
  under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) (ODbL).
- **Numbers:** the address lists of San Bernardino, Riverside, Orange and Los Angeles counties,
  collected by OpenAddresses. The counties don't vouch for them, and they can be out of date.
- Both were read from the Overture Maps Foundation's release 2026-12-16.0 (overturemaps.org).
  TomTom's roads in that release are left out.

`units.pack` is a database made from these and is offered under the same license, the ODbL.
