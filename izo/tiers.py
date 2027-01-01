"""Read IZO tier polygons from the city's tier map PDF, georeference them to census tracts, write izo/tiers.json."""
import pdfplumber, json, numpy as np, sys
sys.path.insert(0, ".")
from matplotlib.path import Path
from scipy.spatial import cKDTree
from wards import WARDS
COL = {(1.0, 0.82353, 0.34118): 1, (1.0, 0.34118, 0.34118): 2}
polys = []
with pdfplumber.open("izo/tiermap.pdf") as d:
    pg = d.pages[0]
    for o in pg.curves + pg.rects:
        c = o.get("non_stroking_color"); c = tuple(round(v, 5) for v in c) if isinstance(c, (list, tuple)) else None
        if o.get("fill") and c in COL:
            pts = np.array(o.get("pts") or [(o["x0"], o["top"]), (o["x1"], o["top"]), (o["x1"], o["bottom"]), (o["x0"], o["bottom"])], float)
            if pts[:, 1].min() < 200 and pts[:, 1].max() < 200:   # legend swatches
                continue
            polys.append((COL[c], pts))
print("tier polygons", len(polys), {t: sum(1 for p in polys if p[0] == t) for t in (1, 2)})
K = np.cos(np.radians(40.72))
def m(lon, lat): return np.c_[np.asarray(lon) * K * 111320, np.asarray(lat) * 110540]
# JC tracts: Hudson tracts whose interior point falls in a ward
T = []
for f in json.load(open("izo/hudson_tracts.geojson"))["features"]:
    p = f["properties"]; lon, lat = float(p["INTPTLON"]), float(p["INTPTLAT"])
    if any(w[2].contains_point((lon, lat)) for w in WARDS):
        T.append((p["GEOID"], lon, lat, f["geometry"]))
print("JC tracts", len(T))
# vertices: PDF tier polygons (y down) vs tract boundaries
P = np.vstack([p[1] for p in polys]); P[:, 1] *= -1
G = np.vstack([m(*np.array(r)[:, :2].T) for _, _, _, g in T for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]) for r in poly[:1]])
tree = cKDTree(G)
def umeyama(X, Y):
    mx, my = X.mean(0), Y.mean(0); Xc, Yc = X - mx, Y - my
    U, S, Vt = np.linalg.svd(Yc.T @ Xc / len(X)); D = np.eye(2)
    if np.linalg.det(U @ Vt) < 0: D[1, 1] = -1
    R = U @ D @ Vt; s = np.trace(np.diag(S) @ D) / Xc.var(0).sum(); return s, R, my - s * R @ mx
s = np.sqrt(G.var(0).sum() / P.var(0).sum()); R = np.eye(2); t = G.mean(0) - s * P.mean(0)
best = None
for deg in (-6, -3, 0, 3, 6):
    th = np.radians(deg); R0 = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
    s_, R_, t_ = s, R0, G.mean(0) - s * R0 @ P.mean(0)
    for _ in range(60):
        _, i = tree.query(s_ * (R_ @ P.T).T + t_); s_, R_, t_ = umeyama(P, G[i])
    e = tree.query(s_ * (R_ @ P.T).T + t_)[0]
    if best is None or np.median(e) < best[0]: best = (np.median(e), s_, R_, t_)
err, s, R, t = best
print(f"fit: median vertex error {err:.1f} m, scale {s:.2f} m/pt")
paths = [(tier, Path(s * (R @ (pts * [1, -1]).T).T + t)) for tier, pts in polys]
tiers = {}; unresolved = []
for gid, lon, lat, g in T:
    # sample points inside the tract; majority tier
    votes = {1: 0, 2: 0}
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        ring = np.array(poly[0])[:, :2]; pth = Path(ring); mn, mx = ring.min(0), ring.max(0)
        S = np.c_[np.random.default_rng(1).uniform(mn[0], mx[0], 600), np.random.default_rng(2).uniform(mn[1], mx[1], 600)]
        S = S[pth.contains_points(S)]; Sm = m(S[:, 0], S[:, 1])
        for tier, pp in paths:
            votes[tier] += int(pp.contains_points(Sm).sum())
    if votes[1] + votes[2] == 0:
        unresolved.append(gid); continue
    tiers[gid] = 2 if votes[2] > votes[1] else 1
json.dump(tiers, open("izo/tiers.json", "w"), indent=0)
print("tracts assigned", len(tiers), "tier 2:", sum(1 for v in tiers.values() if v == 2), "unresolved (NJSEA / no fill):", unresolved)
