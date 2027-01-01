"""Walking distance (m) along streets from every lot to the nearest PATH station and light-rail station.
Streets = land not covered by any tax lot (public right-of-way) within 35 m of a lot (drops open water).
Grid shortest paths (6 m cells, 8-connected) from station entrances. Writes walk_dist.json {block-lot: [path_m, path_station, hblr_m, hblr_station]}."""
import json, numpy as np, math
from matplotlib.path import Path
from scipy import ndimage
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
C = 6.0
K = math.cos(math.radians(40.72))
feats = json.load(open("lots.geojson"))["features"]
allx = []; ally = []
for f in feats:
    g = f["geometry"]
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        a = np.array(poly[0])[:, :2]; allx.append(a[:, 0]); ally.append(a[:, 1])
x0, x1 = min(v.min() for v in allx), max(v.max() for v in allx); y0, y1 = min(v.min() for v in ally), max(v.max() for v in ally)
def to_xy(lon, lat): return (np.asarray(lon) - x0) * K * 111320, (np.asarray(lat) - y0) * 110540
W = int((x1 - x0) * K * 111320 / C) + 2; H = int((y1 - y0) * 110540 / C) + 2
print("grid", W, H)
lot = np.zeros((H, W), bool); lotid = np.full((H, W), -1, np.int32)
gx, gy = np.meshgrid(np.arange(W) * C + C / 2, np.arange(H) * C + C / 2)
keys = []
for i, f in enumerate(feats):
    keys.append(f'{f["properties"]["block"]}-{f["properties"]["lot"]}')
    g = f["geometry"]
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        a = np.array(poly[0])[:, :2]; px, py = to_xy(a[:, 0], a[:, 1])
        c0, c1 = max(0, int(px.min() // C)), min(W - 1, int(px.max() // C) + 1)
        r0, r1 = max(0, int(py.min() // C)), min(H - 1, int(py.max() // C) + 1)
        if c1 < c0 or r1 < r0: continue
        sub = np.c_[gx[r0:r1 + 1, c0:c1 + 1].ravel(), gy[r0:r1 + 1, c0:c1 + 1].ravel()]
        ins = Path(np.c_[px, py]).contains_points(sub).reshape(r1 - r0 + 1, c1 - c0 + 1)
        lot[r0:r1 + 1, c0:c1 + 1] |= ins
        blk = lotid[r0:r1 + 1, c0:c1 + 1]; blk[ins] = i
dist_to_lot = ndimage.distance_transform_edt(~lot) * C
# open, walkable lots (parking lots, plazas, parks, private streets) also carry pedestrians; rail right-of-way does not
import re
WALKABLE = re.compile(r"PARKING|PAVED|PLAZA|^PARK$|PARK\b|PLAYGROUND|WALKWAY|PRIVATE ROW|^ROW$|R\.O\.W|STREET|TRANS\.? CENTER|PATH STATION", re.I)
RAIL = re.compile(r"RAIL|TRACK|MAIN STEM|CLASS II|2ND CLASS|TUNNEL", re.I)
RAIL_OWN = re.compile(r"CONRAIL|CONSOLIDATED R|NORFOLK|N\.?\s?J\.?\s*TRANSIT|NEW JERSEY TRANSIT", re.I)
walk_lot = np.zeros(len(feats), bool)
for i, f in enumerate(feats):
    d = f["properties"].get("bldg_desc") or ""; o = f["properties"].get("owner") or ""
    walk_lot[i] = bool(WALKABLE.search(d)) and not RAIL.search(d) and not (RAIL_OWN.search(o) and re.search(r"ROW|R\.O\.W", d))
# station parking (park-and-ride and NJ Transit station lots) is walkable too, whatever its tax description
_fp = json.load(open("featured_public.json"))
STATION_LOTS = {"15802-3", "15802-4", "15802-6", "15802-22", "15802-24"} | set(_fp.get("NJ Transit station parking / station-area land", []))
for i, f in enumerate(feats):
    if f'{f["properties"]["block"]}-{f["properties"]["lot"]}' in STATION_LOTS:
        walk_lot[i] = True
open_lot = lot & (lotid >= 0) & walk_lot[np.clip(lotid, 0, None)]
street = ((~lot) & (dist_to_lot <= 35)) | open_lot
print("street cells", int(street.sum()))
idx = -np.ones((H, W), np.int64); n = int(street.sum()); idx[street] = np.arange(n)
rows, cols, wts = [], [], []
for dr, dc, w in ((0, 1, 1), (1, 0, 1), (1, 1, 2 ** .5), (1, -1, 2 ** .5)):
    a = street[max(0, -dr):H - max(0, dr), max(0, -dc):W - max(0, dc)] if True else None
    A = street[0:H - dr, max(0, -dc):W - max(0, dc)]
    B = street[dr:H, max(0, dc):W - max(0, -dc) if max(0, -dc) else W]
    B = street[dr:H, (dc if dc > 0 else 0):(W if dc >= 0 else W + dc)]
    A = street[0:H - dr, (0 if dc >= 0 else -dc):(W - dc if dc > 0 else W)]
    both = A & B
    ia = idx[0:H - dr, (0 if dc >= 0 else -dc):(W - dc if dc > 0 else W)][both]
    ib = idx[dr:H, (dc if dc > 0 else 0):(W if dc >= 0 else W + dc)][both]
    rows += [ia, ib]; cols += [ib, ia]; wts += [np.full(len(ia), w * C)] * 2
G = csr_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))
STATIONS = [("Journal Square PATH", 40.732141, -74.063114, "PATH"), ("Grove Street PATH", 40.719671, -74.043117, "PATH"),
            ("Exchange Place PATH", 40.7162, -74.032981, "PATH"), ("Newport PATH", 40.726676, -74.034757, "PATH"),
            ("Danforth Ave", 40.6924, -74.0873, "HBLR"), ("Richard St", 40.6991, -74.0787, "HBLR"),
            ("Martin Luther King Dr", 40.7121, -74.0773, "HBLR"), ("West Side Ave", 40.7146, -74.0873, "HBLR"),
            ("Garfield Ave", 40.7105, -74.0710, "HBLR"), ("Liberty State Park", 40.7092, -74.0579, "HBLR"),
            ("Jersey Ave", 40.7151, -74.0486, "HBLR"), ("Marin Blvd", 40.7145, -74.0434, "HBLR"),
            ("Essex St", 40.7129, -74.0359, "HBLR"), ("Exchange Place", 40.7160, -74.0342, "HBLR"),
            ("Harborside", 40.7194, -74.0340, "HBLR"), ("Harsimus Cove", 40.7225, -74.0372, "HBLR"),
            ("Pavonia-Newport", 40.730567, -74.036085, "HBLR")]
sr, sc = np.nonzero(street)
# one virtual source node per station, linked to every street cell within 80 m (stations have several entrances)
extra_r, extra_c, extra_w = [], [], []
for si, (name, la, lo, kind) in enumerate(STATIONS):
    px, py = to_xy(lo, la); d = np.sqrt((sc * C + C / 2 - px) ** 2 + (sr * C + C / 2 - py) ** 2)
    near = np.nonzero(d <= (150 if "Journal Square" in name else 100))[0]
    if not len(near): near = np.array([int(np.argmin(d))])
    extra_r.append(np.full(len(near), n + si)); extra_c.append(near); extra_w.append(d[near] + 1e-3)
er = np.concatenate(extra_r); ec = np.concatenate(extra_c); ew = np.concatenate(extra_w)
G2 = csr_matrix((np.concatenate([G.data, ew, ew]),
                 (np.concatenate([G.tocoo().row, er, ec]), np.concatenate([G.tocoo().col, ec, er]))), shape=(n + len(STATIONS), n + len(STATIONS)))
D = dijkstra(G2, indices=list(range(n, n + len(STATIONS))), directed=False)[:, :n]
# each lot: nearest street cell adjacent to the lot (within 2 cells of its boundary)
grow = ndimage.binary_dilation(lot, iterations=2)
out = {}
dil_id = lotid.copy()
# map each street cell to adjacent lot ids via a small neighborhood scan
best = {}
for dr in range(-2, 3):
    for dc in range(-2, 3):
        sh = np.full_like(lotid, -1)
        sh[max(0, dr):H + min(0, dr), max(0, dc):W + min(0, dc)] = lotid[max(0, -dr):H - max(0, dr), max(0, -dc):W - max(0, dc)]
        m = street & (sh >= 0)
        ids = sh[m]; cells = idx[m]
        for kind in ("PATH", "HBLR"):
            ks = [i for i, s in enumerate(STATIONS) if s[3] == kind]
            dk = D[ks][:, cells]; jmin = dk.argmin(0); dmin = dk[jmin, np.arange(len(cells))]
            order = np.argsort(dmin)[::-1]           # write larger first so smaller wins
            arr = best.setdefault(kind, (np.full(len(feats), np.inf), np.full(len(feats), -1)))
            dv, sv = arr
            upd = dmin < dv[ids]
            # vectorized min per id
            np.minimum.at(dv, ids, dmin)
            st_for = np.array(ks)[jmin]
            sel = dmin <= dv[ids] + 1e-6
            sv[ids[sel]] = st_for[sel]
for i, k in enumerate(keys):
    p_d, p_s = best["PATH"][0][i], best["PATH"][1][i]; h_d, h_s = best["HBLR"][0][i], best["HBLR"][1][i]
    out[k] = [None if not np.isfinite(p_d) else round(float(p_d)), STATIONS[p_s][0] if p_s >= 0 else None,
              None if not np.isfinite(h_d) else round(float(h_d)), STATIONS[h_s][0] if h_s >= 0 else None]
json.dump(out, open("walk_dist.json", "w"))
print("lots with a walking distance:", sum(1 for v in out.values() if v[0] is not None), "of", len(out))
