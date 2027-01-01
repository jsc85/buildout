"""Palisades Preservation Overlay District (PPOD, LDO § 345-60.1) from the city's Interactive Zoning Map
(ppod/ppod.geojson), plus an approximate cliff line to tell lots on the cliff face from the rest of the overlay.
The city's PPOD map isn't in the GIS data we have, so the cliff top is traced from the east edge of the cliff-top
streets (Ogden Ave north, Palisade Ave south) and extended past Newark Ave to Academy St (147 Academy St sits
about 66 ft from the cliff face per its PPOD compliance letter). PPOD rules apply within 450 ft of the cliff face.
Writes cliff_lots.json {block-lot: [distance_m, side, compactness, factor, reason]}."""
import json, math, numpy as np
K = math.cos(math.radians(40.74))
TOP = [(40.7513, -74.0395), (40.74914, -74.04018), (40.74757, -74.04031), (40.74588, -74.04103), (40.74405, -74.04278),
       (40.7429, -74.0433), (40.74093, -74.0448), (40.73989, -74.04504), (40.73857, -74.04596), (40.73722, -74.04764),
       (40.73547, -74.04895), (40.73435, -74.04964), (40.7333, -74.05052), (40.73239, -74.05121), (40.73128, -74.05239),
       (40.7298, -74.05384), (40.7281, -74.0572), (40.7261, -74.0610), (40.7238, -74.0628)]
P = np.array([(lo * K * 111320, la * 110540) for la, lo in TOP])
def seg_dist(q):
    best = (1e18, 0)
    for a, b in zip(P[:-1], P[1:]):
        ab = b - a; t = np.clip(np.dot(q - a, ab) / np.dot(ab, ab), 0, 1); c = a + t * ab; d = np.linalg.norm(q - c)
        if d < best[0]:
            best = (d, np.sign(ab[0] * (q - a)[1] - ab[1] * (q - a)[0]))   # line runs north->south, so >0 (left) is east: cliff face / base side
    return best
from matplotlib.path import Path
PP = [Path(np.array(r[0])) for r in [json.load(open("ppod/ppod.geojson"))["features"][0]["geometry"]["coordinates"]]]
rng = np.random.default_rng(3)
def in_ppod_share(rings):
    tot = hit = 0
    for r in rings:
        mn, mx = r.min(0), r.max(0); S = np.c_[rng.uniform(mn[0], mx[0], 300), rng.uniform(mn[1], mx[1], 300)]
        S = S[Path(r).contains_points(S)]
        if not len(S): S = r.mean(0, keepdims=True)
        tot += len(S); hit += sum(p.contains_points(S).sum() for p in PP)
    return hit / tot if tot else 0
out = {}
for f in json.load(open("lots.geojson"))["features"]:
    g = f["geometry"]; p = f["properties"]
    rings = [np.array(poly[0])[:, :2] for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"])]
    V = np.vstack([np.c_[r[:, 0] * K * 111320, r[:, 1] * 110540] for r in rings])
    if np.linalg.norm(V.mean(0) - P.mean(0)) > 4000: continue
    dmin, side = min((seg_dist(v) for v in V), key=lambda t: t[0])
    share = in_ppod_share(rings)
    if share < 0.1: continue                        # only lots at least 10% inside the overlay
    area = p["area_sqft"] * 0.0929
    per = sum(np.sum(np.linalg.norm(np.diff(np.c_[r[:, 0] * K * 111320, r[:, 1] * 110540], axis=0), axis=1)) for r in rings)
    comp = 4 * math.pi * area / per ** 2 if per else 1
    on_face = side > 0 and dmin <= 70               # just east of the cliff-top street: the face itself or its foot
    awkward = comp < 0.4 or p["area_sqft"] < 5000
    big_flat = p["area_sqft"] >= 43560 and comp >= 0.5      # large, regular lot: room to build on its level part
    if on_face and big_flat:
        fac, why = 0.8, "at the cliff edge, but large enough to build on its level part (Palisades Preservation Overlay limits apply)"
    elif on_face and awkward:
        fac, why = 0.25, "on the cliff face, irregular or small lot"
    elif on_face:
        fac, why = 0.5, "on the cliff face"
    else:
        fac, why = 0.8, "in the Palisades Preservation Overlay (height limit near the cliff, setbacks, geotechnical review)"
    out[f'{p["block"]}-{p["lot"]}'] = [round(float(dmin)), int(side), round(comp, 2), fac, why]
json.dump(out, open("cliff_lots.json", "w"))
import collections
print(len(out), collections.Counter(v[3] for v in out.values()))
