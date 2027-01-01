"""Georeference a plan's map pages using tax-block labels as control points, then split plan-wide home counts
by plan block. Usage: python3 blockgeo.py <pdf> <taxblock_page> <planblock_page> <zone> <table.json> [label_regex]"""
import json, re, sys, subprocess, numpy as np, collections
from matplotlib.path import Path
pdf, p_tax, p_blk, zone, table_f = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
LABELS_FILE = p_tax == 0   # 0 = use labels already georeferenced by block_fit.py (outline fit)
lab_re = sys.argv[6] if len(sys.argv) > 6 else r"\d{1,2}[A-Za-z]?P?"
table = {k.upper(): v for k, v in json.load(open(table_f)).items()}
def words(page):
    html = subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), "-bbox", pdf, "-"], capture_output=True, text=True).stdout
    return [(w[4], (float(w[0]) + float(w[2])) / 2, (float(w[1]) + float(w[3])) / 2)
            for w in re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]+)</word>', html)]
K = np.cos(np.radians(40.71))
def m(lon, lat): return np.array([lon * K * 111320, lat * 110540])
lots = json.load(open("lots_joined.json"))
byblock = collections.defaultdict(list)
for x in lots:
    byblock[x["block"]].append(x)
inplan = collections.defaultdict(list)
for x in lots:
    if x["zone"] == zone:
        inplan[x["block"]].append(x)
if LABELS_FILE:
    lf = json.load(open(f"blocks_{zone.replace(' ', '_')}.json")); labs = {}
    for l in lf["labels"]:
        W = l["block"].upper()
        if W not in labs:
            labs[W] = m(l["lon"], l["lat"])
    ref_err = lf["err_m"]; s = R = t = None
    print("plan blocks located", len([b for b in table if b in labs]), "of", len(table), "missing", sorted(set(table) - set(labs)))
else:
    # control points: tax block labels -> area-weighted centroid of that block's lots
    ctrl = []
    for w, px, py in words(p_tax):
        if re.fullmatch(r"\d{4,5}", w) and w in byblock:
            L = inplan.get(w) or byblock[w]; A = sum(x["area_sqft"] for x in L)
            c = sum(m(x["lon"], x["lat"]) * x["area_sqft"] for x in L) / A
            ctrl.append((w, np.array([px, -py]), c))
    def umeyama(X, Y):
        mx, my = X.mean(0), Y.mean(0); Xc, Yc = X - mx, Y - my
        U, S, Vt = np.linalg.svd(Yc.T @ Xc / len(X)); D = np.eye(2)
        if np.linalg.det(U @ Vt) < 0: D[1, 1] = -1
        R = U @ D @ Vt; s = np.trace(np.diag(S) @ D) / Xc.var(0).sum(); return s, R, my - s * R @ mx
    X = np.array([c[1] for c in ctrl]); Y = np.array([c[2] for c in ctrl])
    keep = np.ones(len(ctrl), bool)
    for _ in range(3):   # drop outliers (labels placed off-center, e.g. for big irregular blocks)
        s, R, t = umeyama(X[keep], Y[keep]); res = np.linalg.norm(s * (R @ X.T).T + t - Y, axis=1)
        keep = res < max(60, 2.5 * np.median(res[keep]))
    s, R, t = umeyama(X[keep], Y[keep]); res = np.linalg.norm(s * (R @ X.T).T + t - Y, axis=1)
    # refine with lot-number labels: match each number to the same-numbered lot nearest its predicted position
    lot_xy = collections.defaultdict(list)
    for x in lots:
        lot_xy[x["lot"].split(".")[0]].append(m(x["lon"], x["lat"]))
    lot_xy = {k: np.array(v) for k, v in lot_xy.items()}
    lotlabs = [(w, np.array([px, -py])) for w, px, py in words(p_tax) if re.fullmatch(r"\d{1,3}(\.\d\d)?", w)]
    for it, rad in enumerate((80, 50, 35, 25)):
        A_, B_ = [], []
        for w, p in lotlabs:
            c = lot_xy.get(w.split(".")[0])
            if c is None: continue
            q = s * (R @ p) + t; d = np.linalg.norm(c - q, axis=1); j = d.argmin()
            if d[j] < rad: A_.append(p); B_.append(c[j])
        if len(A_) >= 8:
            A_, B_ = np.array(A_), np.array(B_); s, R, t = umeyama(A_, B_)
            rr = np.linalg.norm(s * (R @ A_.T).T + t - B_, axis=1)
            ref_err = float(np.median(rr))
            print(f"  refine {it}: {len(A_)} lot labels, median residual {np.median(rr):.0f} m")
    res = np.linalg.norm(s * (R @ X.T).T + t - Y, axis=1)
    print(f"{zone}: {keep.sum()}/{len(ctrl)} tax-block control points, median residual {np.median(res[keep]):.0f} m, scale {s:.2f} m/pt")
    for (w, _, _), r_, k in zip(ctrl, res, keep): print(f"   {w}: {r_:.0f} m{'' if k else ' (dropped)'}")
    labs = {}
    for w, px, py in words(p_blk):
        W = w.upper()
        if re.fullmatch(lab_re, w) and W in table and W not in labs:
            labs[W] = s * (R @ np.array([px, -py])) + t
    missing = sorted(set(table) - set(labs)); print("plan blocks located", len(labs), "of", len(table), "missing", missing)

# split lots among plan blocks: sample points in each lot, nearest block label (within the plan area)
geo = {}
for f in json.load(open("lots.geojson"))["features"]:
    geo[(f["properties"]["block"], f["properties"]["lot"])] = f["geometry"]
names = list(labs); P = np.array([labs[n] for n in names])
from scipy.spatial import cKDTree
tree = cKDTree(P)
share = collections.defaultdict(dict)   # block -> {lot: sampled area}
rng = np.random.default_rng(0)
for x in lots:
    if x["zone"] != zone:
        continue
    g = geo.get((x["block"], x["lot"]))
    if not g: continue
    pts_all = []
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        ring = np.array(poly[0])[:, :2]; pp = Path(ring); mn, mx = ring.min(0), ring.max(0)
        S = np.c_[rng.uniform(mn[0], mx[0], 400), rng.uniform(mn[1], mx[1], 400)]; S = S[pp.contains_points(S)]
        pts_all.append(S)
    S = np.vstack(pts_all) if pts_all else np.zeros((0, 2))
    if not len(S): continue
    d, i = tree.query(np.c_[S[:, 0] * K * 111320, S[:, 1] * 110540])
    i = i[d < 250]
    for j, cnt in collections.Counter(i).items():
        share[names[j]][f'{x["block"]}-{x["lot"]}'] = x["area_sqft"] * cnt / len(S)
json.dump({"err_m": ref_err if "ref_err" in globals() else float(np.median(res[keep])), "blocks": {b: share.get(b, {}) for b in names},
           "homes": table, "labels": {n: [float(v) for v in labs[n]] for n in names}},
          open(f"blocksplit_{zone.replace(' ', '_')}.json", "w"))
