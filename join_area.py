"""Re-assign each lot's zone (and historic district) by majority of points sampled inside the lot,
instead of the centroid alone. Writes lots_joined.json (keeps a backup of the centroid version)."""
import json, shutil, os, collections
import numpy as np
from matplotlib.path import Path
exec(open("join.py").read().split("lots = json.load")[0])  # reuse rings/centroid/Index

if not os.path.exists("lots_joined_centroid.json"):
    shutil.copy("lots_joined.json", "lots_joined_centroid.json")
rows = json.load(open("lots_joined_centroid.json"))
lots = json.load(open("lots.geojson"))["features"]
zon = json.load(open("zoning.geojson"))["features"]
his = json.load(open("historic.geojson"))["features"]
geo = {(f["properties"]["block"], f["properties"]["lot"]): f["geometry"] for f in lots}

def samples(g, n=7):
    pts = []
    for poly in rings(g):
        ext = Path(np.asarray(poly[0])[:, :2]); b = ext.get_extents()
        xs = np.linspace(b.x0, b.x1, n + 2)[1:-1]; ys = np.linspace(b.y0, b.y1, n + 2)[1:-1]
        grid = np.array([(x, y) for x in xs for y in ys])
        pts += list(grid[ext.contains_points(grid)])
    return pts

all_pts, owner = [], []
for i, r in enumerate(rows):
    g = geo.get((r["block"], r["lot"]))
    p = samples(g) if g else []
    if not p:
        p = [(r["lon"], r["lat"])]
    all_pts += p; owner += [i] * len(p)
zi, hi = Index(zon), Index(his)
zh, hh = zi.lookup(all_pts), hi.lookup(all_pts)
zc = collections.defaultdict(collections.Counter); hc = collections.defaultdict(collections.Counter); n = collections.Counter()
for i, z, h in zip(owner, zh, hh):
    n[i] += 1
    if z:
        z = sorted(z, key=lambda q: q["REPLAN"] != "Yes")[0]
        zc[i][(z["ZONE"], z["NAME"], z["REPLAN"] == "Yes", z["LINK"])] += 1
    if h:
        hc[i][h[0]["Name"]] += 1
changed = collections.Counter(); hist_changed = 0
for i, r in enumerate(rows):
    if zc[i]:
        (zone, name, redev, link), _ = zc[i].most_common(1)[0]
        if zone != r["zone"]:
            changed[(r["zone"], zone)] += 1
        r["zone"], r["zone_name"], r["redev"], r["zone_link"] = zone, name, redev, link
    newh = None
    if hc[i]:
        hn, cnt = hc[i].most_common(1)[0]
        newh = hn if cnt >= n[i] / 2 else None
    if newh != r["historic"]:
        hist_changed += 1
    r["historic"] = newh
json.dump(rows, open("lots_joined.json", "w"))
print("lots whose zone changed:", sum(changed.values()), "| historic changed:", hist_changed)
print(changed.most_common(15))
