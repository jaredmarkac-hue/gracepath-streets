#!/usr/bin/env python3
"""OpenStreetMap, as given out by the Overture Maps Foundation (ODbL), for one small box:
land use (parks, dog parks, grass), infrastructure (fences, gates), paths, buildings."""
import sys
from concurrent.futures import ThreadPoolExecutor
import pyarrow as pa, pyarrow.compute as pc, pyarrow.fs as fs, pyarrow.parquet as pq

out = sys.argv[1]
S, W, N, E = map(float, sys.argv[2:6])
RELEASE = sys.argv[6] if len(sys.argv) > 6 else "2026-12-16.0"
s3 = fs.S3FileSystem(anonymous=True, region="us-west-2")
WANT = [("base", "land_use"), ("base", "infrastructure"), ("base", "land"), ("transportation", "segment"), ("buildings", "building")]

def groups(path):
    f = pq.ParquetFile(path, filesystem=s3); md = f.metadata
    at = {md.schema.column(i).path: i for i in range(md.num_columns)}
    hits = []
    for g in range(md.num_row_groups):
        lo = lambda c: md.row_group(g).column(at["bbox." + c]).statistics.min
        hi = lambda c: md.row_group(g).column(at["bbox." + c]).statistics.max
        if lo("xmin") < E and hi("xmax") > W and lo("ymin") < N and hi("ymax") > S: hits.append(g)
    return path, hits

def read(job):
    path, g = job
    t = pq.ParquetFile(path, filesystem=s3).read_row_group(g)
    b = t["bbox"].combine_chunks()
    keep = pc.and_(pc.and_(pc.less(pc.struct_field(b, "xmin"), E), pc.greater(pc.struct_field(b, "xmax"), W)),
                   pc.and_(pc.less(pc.struct_field(b, "ymin"), N), pc.greater(pc.struct_field(b, "ymax"), S)))
    return t.filter(keep)

for theme, kind in WANT:
    folder = f"overturemaps-us-west-2/release/{RELEASE}/theme={theme}/type={kind}"
    files = [i.path for i in s3.get_file_info(fs.FileSelector(folder)) if i.size]
    with ThreadPoolExecutor(24) as pool:
        jobs = [(p, g) for p, hits in pool.map(groups, files) for g in hits]
    with ThreadPoolExecutor(4) as pool:
        parts = [t for t in pool.map(read, jobs) if t.num_rows]
    if not parts: print(kind, 0, flush=True); continue
    table = pa.concat_tables(parts, promote_options="permissive")
    pq.write_table(table, f"{out}/{kind}.parquet")
    print(kind, table.num_rows, flush=True)
