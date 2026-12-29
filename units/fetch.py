#!/usr/bin/env python3
"""Downloads the two free lists the unit spots are made from, for one box.

  python3 -I fetch.py OUT_FOLDER SOUTH WEST NORTH EAST [RELEASE]

- addresses: the counties' own address points, one per apartment or space. Collected by
  OpenAddresses and given out by the Overture Maps Foundation.
- roads and gates: OpenStreetMap, as given out by the Overture Maps Foundation (ODbL).

Both are read from Overture's public bucket. No account and no key. Needs pyarrow.
"""
import sys
from concurrent.futures import ThreadPoolExecutor

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.fs as fs
import pyarrow.parquet as pq

out = sys.argv[1]
S, W, N, E = map(float, sys.argv[2:6])
RELEASE = sys.argv[6] if len(sys.argv) > 6 else "2026-12-16.0"
s3 = fs.S3FileSystem(anonymous=True, region="us-west-2")

WANT = [
    ("addresses", "address", ["number", "street", "unit", "geometry", "sources", "bbox"]),
    ("transportation", "segment", ["subtype", "class", "subclass", "names", "connectors", "access_restrictions",
                                   "sources", "geometry", "bbox"]),
    ("base", "infrastructure", ["class", "source_tags", "geometry", "bbox"]),
]


def groups(path):
    """The parts of one file that touch the box."""
    f = pq.ParquetFile(path, filesystem=s3)
    md = f.metadata
    at = {md.schema.column(i).path: i for i in range(md.num_columns)}
    hits = []
    for g in range(md.num_row_groups):
        lo = lambda c: md.row_group(g).column(at["bbox." + c]).statistics.min
        hi = lambda c: md.row_group(g).column(at["bbox." + c]).statistics.max
        if lo("xmin") < E and hi("xmax") > W and lo("ymin") < N and hi("ymax") > S:
            hits.append(g)
    return path, hits


def read(job):
    path, g, cols = job
    t = pq.ParquetFile(path, filesystem=s3).read_row_group(g, columns=cols)
    b = t["bbox"].combine_chunks()
    x, y = pc.struct_field(b, "xmin"), pc.struct_field(b, "ymin")
    keep = pc.and_(pc.and_(pc.greater(x, W), pc.less(x, E)), pc.and_(pc.greater(y, S), pc.less(y, N)))
    return t.filter(keep).drop_columns(["bbox"])


for theme, kind, cols in WANT:
    folder = f"overturemaps-us-west-2/release/{RELEASE}/theme={theme}/type={kind}"
    files = [i.path for i in s3.get_file_info(fs.FileSelector(folder)) if i.size]
    with ThreadPoolExecutor(24) as pool:
        jobs = [(p, g, cols) for p, hits in pool.map(groups, files) for g in hits]
    with ThreadPoolExecutor(4) as pool:
        parts = [t for t in pool.map(read, jobs) if t.num_rows]
    table = pa.concat_tables(parts, promote_options="permissive")
    if kind == "infrastructure":
        table = table.filter(pc.is_in(table["class"], pa.array(["gate", "lift_gate", "swing_gate"])))
    pq.write_table(table, f"{out}/{kind}.parquet")
    print(kind, table.num_rows, flush=True)
