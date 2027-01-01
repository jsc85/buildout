import json, re, numpy as np
from scipy.spatial import cKDTree
paths = json.load(open("plans/jsq93_paths.json"))
P = np.array(paths[0][1], float); P[:, 1] *= -1           # pdf (y down) -> y up
z = json.load(open("zoning.geojson"))["features"]
g = [f for f in z if f["properties"]["ZONE"] == "Journal Square 2060" and f["properties"]["ACRE"] > 100][0]["geometry"]
ring = np.array((g["coordinates"] if g["type"] == "Polygon" else g["coordinates"][0])[0], float)[:, :2]
lon0, lat0 = ring[:, 0].mean(), ring[:, 1].mean()
K = np.cos(np.radians(lat0))
G = np.c_[(ring[:, 0] - lon0) * K * 111320, (ring[:, 1] - lat0) * 110540]

def densify(a, n=4000):
    seg = np.diff(np.r_[a, a[:1]], axis=0); L = np.linalg.norm(seg, axis=1); t = np.linspace(0, L.sum(), n, endpoint=False)
    c = np.r_[0, np.cumsum(L)]; out = []
    for v in t:
        i = np.searchsorted(c, v, side="right") - 1; f = (v - c[i]) / L[i] if L[i] else 0; out.append(a[i] + f * seg[i])
    return np.array(out)
Pd, Gd = densify(P), densify(G); tree = cKDTree(Gd)

def umeyama(X, Y):
    mx, my = X.mean(0), Y.mean(0); Xc, Yc = X - mx, Y - my
    U, S, Vt = np.linalg.svd(Yc.T @ Xc / len(X)); D = np.eye(2)
    if np.linalg.det(U @ Vt) < 0: D[1, 1] = -1
    R = U @ D @ Vt; s = np.trace(np.diag(S) @ D) / Xc.var(0).sum(); t = my - s * R @ mx
    return s, R, t
best = None
s0 = np.sqrt(Gd.var(0).sum() / Pd.var(0).sum())
for deg in range(0, 360, 5):
    th = np.radians(deg); R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
    s, t = s0, Gd.mean(0) - s0 * R @ Pd.mean(0)
    for _ in range(40):
        Y = s * (R @ Pd.T).T + t; d, idx = tree.query(Y)
        s, R, t = umeyama(Pd, Gd[idx])
    err = tree.query(s * (R @ Pd.T).T + t)[0].mean()
    if best is None or err < best[0]: best = (err, s, R, t, deg)
err, s, R, t, deg = best
print(f"fit error {err:.1f} m (mean), scale {s:.3f} m/pt, init {deg} deg, rotation {np.degrees(np.arctan2(R[1,0],R[0,0])):.1f} deg")

# markers: single capital letters A-E of marker size inside the map area
html = open("plans/jsq93.html").read()
w = re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([A-E])</word>', html)
marks = []
for a, b, c, d, L in w:
    a, b, c, d = map(float, (a, b, c, d))
    if 4 <= c - a <= 6 and 12 <= d - b <= 13.5 and b > 110:
        marks.append((L, (a + c) / 2, -(b + d) / 2))
M = np.array([[m[1], m[2]] for m in marks]); W = s * (R @ M.T).T + t
ll = np.c_[W[:, 0] / (K * 111320) + lon0, W[:, 1] / 110540 + lat0]
json.dump([{"bonus": m[0], "lon": float(p[0]), "lat": float(p[1])} for m, p in zip(marks, ll)], open("jsq_corner_markers.json", "w"))
print(len(marks), "markers:", {k: sum(1 for m in marks if m[0] == k) for k in "ABCDE"})
