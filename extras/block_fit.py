"""Georeference a plan's block map (vector PDF) to the GIS plan outline and assign lots to plan blocks."""
import json, re, sys, numpy as np, pdfplumber, subprocess
from scipy.spatial import cKDTree
pdf, page, zone, labels_re = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
with pdfplumber.open(pdf) as d:
    pg = d.pages[page - 1]
    objs = [(c.get("linewidth") or 0, c.get("pts") or []) for c in pg.curves + pg.lines]
objs = [o for o in objs if len(o[1]) >= int(__import__("os").environ.get("MINPTS", "8"))]
z = json.load(open("zoning.geojson"))["features"]
gs = [f for f in z if f["properties"]["ZONE"] == zone]
g = max(gs, key=lambda f: f["properties"]["ACRE"])["geometry"]
ring = np.array((g["coordinates"] if g["type"] == "Polygon" else max(g["coordinates"], key=lambda r: len(r[0])))[0], float)[:, :2]
lon0, lat0 = ring[:, 0].mean(), ring[:, 1].mean(); K = np.cos(np.radians(lat0))
G = np.c_[(ring[:, 0] - lon0) * K * 111320, (ring[:, 1] - lat0) * 110540]
def densify(a, n=3000):
    seg = np.diff(np.r_[a, a[:1]], axis=0); L = np.linalg.norm(seg, axis=1); c = np.r_[0, np.cumsum(L)]
    out = []
    for v in np.linspace(0, L.sum(), n, endpoint=False):
        i = min(np.searchsorted(c, v, side="right") - 1, len(L) - 1); f = (v - c[i]) / L[i] if L[i] else 0
        out.append(a[i] + f * seg[i])
    return np.array(out)
Gd = densify(G); tree = cKDTree(Gd)
def umeyama(X, Y):
    mx, my = X.mean(0), Y.mean(0); Xc, Yc = X - mx, Y - my
    U, S, Vt = np.linalg.svd(Yc.T @ Xc / len(X)); D = np.eye(2)
    if np.linalg.det(U @ Vt) < 0: D[1, 1] = -1
    R = U @ D @ Vt; s = np.trace(np.diag(S) @ D) / Xc.var(0).sum(); return s, R, my - s * R @ mx
best = None
for lw, pts in sorted(objs, key=lambda o: -(np.ptp(np.array(o[1])[:, 0]) * np.ptp(np.array(o[1])[:, 1])))[:8]:   # largest shapes as boundary candidates
    P = np.array(pts, float); P[:, 1] *= -1
    if np.ptp(P[:, 0]) < 100 or np.ptp(P[:, 1]) < 100: continue
    Pd = densify(P); s0 = np.sqrt(Gd.var(0).sum() / Pd.var(0).sum())
    for deg in range(0, 360, 10):
        th = np.radians(deg); R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]); s, t = s0, Gd.mean(0) - s0 * R @ Pd.mean(0)
        for _ in range(30):
            d_, idx = tree.query(s * (R @ Pd.T).T + t); s, R, t = umeyama(Pd, Gd[idx])
        err = tree.query(s * (R @ Pd.T).T + t)[0].mean()
        if best is None or err < best[0]: best = (err, s, R, t)
err, s, R, t = best
print(f"{zone}: boundary fit error {err:.1f} m, scale {s:.2f} m/pt")
html = subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), "-bbox", pdf, "-"], capture_output=True, text=True).stdout
words = re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]+)</word>', html)
labs = [(w[4], (float(w[0]) + float(w[2])) / 2, -(float(w[1]) + float(w[3])) / 2) for w in words if re.fullmatch(labels_re, w[4])]
M = np.array([[l[1], l[2]] for l in labs]); W = s * (R @ M.T).T + t
out = [{"block": l[0], "lon": float(p[0] / (K * 111320) + lon0), "lat": float(p[1] / 110540 + lat0)} for l, p in zip(labs, W)]
json.dump({"err_m": err, "labels": out}, open(f"blocks_{zone.replace(' ', '_')}.json", "w"))
print(len(out), "block labels:", sorted({o["block"] for o in out}, key=lambda b: (len(b), b)))
