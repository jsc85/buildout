"""Lot geometry screen: can each candidate lot (alone, or combined with adjacent candidate lots) hold what it's valued for?

Writes viability.json: block-lot -> metrics and a status:
  ok            - the lot works on its own
  assemble_same - works only combined with adjacent lots of the same owner
  assemble_mixed- works only combined with nearby lots of other owners (within two rings of neighbours; candidate lots
                  or older low-rise lots that could be bought): holdout risk
  midrise_only  - valued as a tower but too small / narrow for one even combined: valued as mid-rise
  not_viable    - a sliver or tiny lot that can't hold a building even combined
"""
import json, math, csv, collections, re, sys

LAT0 = 40.72; KX = 111320 * math.cos(math.radians(LAT0)); KY = 110540
FT = 3.28084
# thresholds (feet / sq ft)
MIN_AREA = 1500        # smallest buildable lot (a 15x100 lot is the narrowest JC rowhouse lot)
MIN_WIDTH = 15         # narrowest buildable frontage / depth
TOWER_AREA = 10000     # a tower needs ~10,000 sq ft of site (floorplate ~7,000-9,000 sq ft plus setbacks)
TOWER_WIDTH = 60       # and at least ~60 ft in its narrow dimension
MIDRISE_SHARE = 0.4    # tower-valued lots that can't hold a tower: valued at a mid-rise share


def to_xy(ring):
    return [((x + 74.05) * KX, (y - LAT0) * KY) for x, y in ring]


def area_perim(pts):
    a = p = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1; p += math.hypot(x2 - x1, y2 - y1)
    return abs(a) / 2, p


def hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3: return pts
    def cr(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def min_rect(pts):
    """(short side, long side) of the minimum-area bounding rectangle, metres."""
    h = hull(pts)
    if len(h) < 3: return 0.0, 0.0
    best = None
    for i in range(len(h)):
        x1, y1 = h[i]; x2, y2 = h[(i + 1) % len(h)]
        ang = math.atan2(y2 - y1, x2 - x1); c, s = math.cos(ang), math.sin(ang)
        xs = [x * c + y * s for x, y in h]; ys = [-x * s + y * c for x, y in h]
        w, l = max(xs) - min(xs), max(ys) - min(ys)
        if best is None or w * l < best[0]: best = (w * l, min(w, l), max(w, l))
    return best[1], best[2]


def assess(cand, features, pool=None):
    """cand: block-lot -> lot record (owner, rate_basis, rz_basis, rz_potential). features: lots.geojson features.
    pool: other lots that could be bought into an assemblage (older, low-rise, not condos); defaults to candidates only."""
    pool = dict(pool or {}); pool.update(cand)
    num = lambda v: float(v) if v not in ("", None) else 0.0
    geo = {}
    for f in features:
        k = f'{f["properties"]["block"]}-{f["properties"]["lot"]}'
        if k in pool and f.get("geometry"):
            g = f["geometry"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            geo[k] = [to_xy(p[0]) for p in polys]
    # adjacency: lots sharing at least two vertices (within ~0.7 m)
    cell = collections.defaultdict(set)
    for k, polys in geo.items():
        for ring in polys:
            for x, y in ring:
                cell[(round(x / 0.7), round(y / 0.7))].add(k)
    shared = collections.Counter()
    for ks in cell.values():
        ks = sorted(ks)
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                shared[(ks[i], ks[j])] += 1
    nbr = collections.defaultdict(set)
    for (a, b), n in shared.items():
        if n >= 2: nbr[a].add(b); nbr[b].add(a)
    okey = {k: re.sub(r"[^A-Z0-9 ]", "", (pool[k].get("owner") or "").upper())[:18] for k in geo}
    def comp(k, same_owner, depth=2):
        """lots reachable within `depth` rings of adjacency (all same-owner lots, any depth, when same_owner)."""
        seen, frontier = {k}, {k}
        d = 0
        while frontier and (same_owner or d < depth):
            nxt = set()
            for u in frontier:
                nxt |= {v for v in nbr[u] - seen if not same_owner or okey[v] == okey[k]}
            seen |= nxt; frontier = nxt; d += 1
        return sorted(seen)
    def metrics(keys):
        a = sum(area_perim(r)[0] for k in keys for r in geo[k]) * FT * FT
        w, l = min_rect([p for k in keys for r in geo[k] for p in r])
        w, l = w * FT, l * FT
        return a, min(w, a / l if l else 0)      # narrow dimension, allowing for irregular shapes
    def fits(a, w, tw):
        return a >= (TOWER_AREA if tw else MIN_AREA) and w >= (TOWER_WIDTH if tw else MIN_WIDTH)
    out = {}
    for k, polys in geo.items():
        if k not in cand:
            continue
        r = cand[k]
        a, w = metrics([k])
        per = sum(area_perim(p)[1] for p in polys) * FT
        compact = 4 * math.pi * a / per ** 2 if per else 0
        tower = ("apartment" in (r.get("rate_basis") or "") or "apartment" in (r.get("rz_basis") or "")
                 or num(r.get("rz_potential")) / max(a, 1) > 60)
        same, full = comp(k, True), comp(k, False)
        sa, sw = metrics(same) if len(same) > 1 else (a, w)
        fa, fw = metrics(full) if len(full) > 1 else (a, w)
        if fits(a, w, tower):
            st, grp = "ok", []
        elif len(same) > 1 and fits(sa, sw, tower):
            st, grp = "assemble_same", same
        elif len(full) > 1 and fits(fa, fw, tower):
            st, grp = "assemble_mixed", [u for u in full if u in nbr[k]] or full
        elif tower and (fits(a, w, False) or fits(fa, fw, False)):
            st, grp = "midrise_only", []
        else:
            st, grp = "not_viable", []
        out[k] = dict(area=round(a), width=round(w), compact=round(compact, 2), tower=tower, status=st,
                      partners=[u for u in grp if u != k][:6], n_partners=len([u for u in grp if u != k]))
    return out


def main():
    sys.path.insert(0, "share"); import jc_revenue_model as J
    rows = J.load("jc_tax_potential_lots.csv")
    cand = {f'{r["block"]}-{r["lot"]}': r for r in rows if J.num(r["gap_hist"]) > 0 or J.num(r["rz_upside"]) > 0}
    out = assess(cand, json.load(open("lots.geojson"))["features"])
    json.dump(out, open("viability.json", "w"))
    print("viability", dict(collections.Counter(v["status"] for v in out.values())))


if __name__ == "__main__":
    main()
