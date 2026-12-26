"""Build a temporary graph around benchmark points. No production area defaults."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import osmium as osm
import valhalla

source, locations, output, margin = sys.argv[1:]
pad = float(margin)
if pad <= 0:
    raise ValueError("Supply a positive geographic margin in degrees")
points = json.loads(Path(locations).read_text(encoding="utf8"))
lats, lons = zip(*points, strict=True)
south, north = min(lats) - pad, max(lats) + pad
west, east = min(lons) - pad, max(lons) + pad
work = Path(output).resolve()
work.mkdir(exist_ok=True, parents=True)
pbf = work / "network.osm.pbf"
ways = set()
with osm.BackReferenceWriter(pbf, source, remove_tags=False) as writer:
    roads = (
        osm.FileProcessor(source)
        .with_locations("sparse_mem_array")
        .with_filter(osm.filter.EntityFilter(osm.osm.WAY))
        .with_filter(osm.filter.KeyFilter("highway"))
    )
    for way in roads:
        if any(
            n.location.valid() and west <= n.lon <= east and south <= n.lat <= north
            for n in way.nodes
        ):
            writer.add(way)
            ways.add(way.id)
    del roads
    for rel in osm.FileProcessor(source, osm.osm.RELATION).with_filter(
        osm.filter.TagFilter(("type", "restriction"))
    ):
        if all(m.ref in ways for m in rel.members if m.type == "w"):
            writer.add(rel)
print(len(ways), "ways", flush=True)
tiles = work / "tiles"
tiles.mkdir(exist_ok=True)
config = valhalla.get_config(tile_dir=tiles, tile_extract="")
config["mjolnir"]["concurrency"] = 1
cfg = work / "valhalla.json"
cfg.write_text(json.dumps(config), encoding="utf8")
package = Path(valhalla.__file__).parent
env = dict(os.environ)
env["PATH"] = os.pathsep.join(
    [str(package / "bin"), str(package.parent / "pyvalhalla.libs"), env["PATH"]]
)
exe = shutil.which("valhalla_build_tiles", path=env["PATH"])
if not exe:
    raise FileNotFoundError("valhalla_build_tiles")
subprocess.run([exe, "-c", str(cfg), str(pbf)], check=True, cwd=work, env=env)
