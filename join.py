"""Assign each lot to a zoning district and historic district by its centroid."""
import json
import numpy as np
from matplotlib.path import Path


def rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    return geom["coordinates"]  # MultiPolygon


def centroid(geom):
    # area-weighted centroid of exterior rings (holes ignored; fine for lots)
    best = None
    tot_a, cx, cy = 0.0, 0.0, 0.0
    for poly in rings(geom):
        p = np.asarray(poly[0])
        x, y = p[:, 0], p[:, 1]
        cr = x[:-1] * y[1:] - x[1:] * y[:-1]
        a = cr.sum() / 2
        if a == 0:
            continue
        cx += ((x[:-1] + x[1:]) * cr).sum() / 6
        cy += ((y[:-1] + y[1:]) * cr).sum() / 6
        tot_a += a
    if tot_a == 0:
        p = np.asarray(rings(geom)[0][0])
        return p[:, 0].mean(), p[:, 1].mean()
    return cx / tot_a, cy / tot_a


class Index:
    """Polygon layer with bbox prefilter + matplotlib point-in-polygon (holes respected)."""

    def __init__(self, feats):
        self.items = []
        for f in feats:
            if not f.get("geometry"):
                continue
            for poly in rings(f["geometry"]):
                ext = Path(np.asarray(poly[0])[:, :2])
                holes = [Path(np.asarray(h)[:, :2]) for h in poly[1:]]
                b = ext.get_extents()
                self.items.append((b.x0, b.y0, b.x1, b.y1, ext, holes, f["properties"]))

    def lookup(self, pts):
        pts = np.asarray(pts)
        out = [[] for _ in range(len(pts))]
        for x0, y0, x1, y1, ext, holes, props in self.items:
            m = (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)
            idx = np.nonzero(m)[0]
            if not len(idx):
                continue
            inside = ext.contains_points(pts[idx])
            for h in holes:
                inside &= ~h.contains_points(pts[idx])
            for i in idx[inside]:
                out[i].append(props)
        return out


lots = json.load(open("lots.geojson"))["features"]
zon = json.load(open("zoning.geojson"))["features"]
his = json.load(open("historic.geojson"))["features"]

pts = [centroid(f["geometry"]) for f in lots]
zi, hi = Index(zon), Index(his)
zhits, hhits = zi.lookup(pts), hi.lookup(pts)

rows = []
for f, (x, y), zh, hh in zip(lots, pts, zhits, hhits):
    p = dict(f["properties"])
    # prefer redevelopment plan over base zone where they overlap (plan governs)
    zh = sorted(zh, key=lambda z: z["REPLAN"] != "Yes")
    p["zone"] = zh[0]["ZONE"] if zh else None
    p["zone_name"] = zh[0]["NAME"] if zh else None
    p["redev"] = bool(zh) and zh[0]["REPLAN"] == "Yes"
    p["zone_link"] = zh[0]["LINK"] if zh else None
    p["n_zone_hits"] = len(zh)
    p["historic"] = hh[0]["Name"] if hh else None
    p["lon"], p["lat"] = round(x, 6), round(y, 6)
    rows.append(p)

# Neighborhoods (Nov 5 2026): the current lot-by-lot names that both maps and the revaluation model use
# (core/out/lot_hood.json, published by the revaluation model; retired city-field names renamed where a lot is missing
# from it). The model's neighborhood tax rates are computed over these areas too, so rates, labels and the CSV agree.
import os as _os
_LH = json.load(open("core/out/lot_hood.json")) if _os.path.exists("core/out/lot_hood.json") else {}
_HR = json.load(open("core/out/hood_rename.json")) if _os.path.exists("core/out/hood_rename.json") else {}
for r_ in rows:
    k_ = f'{r_["block"]}-{r_["lot"]}'
    h_ = _LH.get(k_) or _HR.get(r_.get("hood") or "", r_.get("hood") or "")
    if h_ == "Jackson Hill": h_ = "Jackson Hill North" if r_.get("ward") in ("F", "B") else "Jackson Hill South"
    r_["hood_city_field"] = r_.get("hood"); r_["hood"] = h_
json.dump(rows, open("lots_joined.json", "w"))
import collections
print("lots", len(rows))
print("no zone", sum(r["zone"] is None for r in rows))
print("multi zone", sum(r["n_zone_hits"] > 1 for r in rows))
print("redev", sum(r["redev"] for r in rows))
print("historic", collections.Counter(r["historic"] for r in rows if r["historic"]))
