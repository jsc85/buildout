"""Redevelopment-plan district lookup from the city's district layer (redev.geojson).

Where two districts of the same plan overlap (an amendment drew a new district over an old one without clipping it,
e.g. Morris Canal's Berry Lane Park - North zone over Industrial - A), the most recently added polygon (highest FID)
wins, since the newer amendment supersedes the older map (Oct 2026 audit, user rule: most recent takes precedence).
"""
import json
import numpy as np
from matplotlib.path import Path

ALIAS = {"Morris Canal": "Moris Canal"}   # the layer has both spellings
_items = []
DATE = {}   # plan -> adoption date in the layer (ms)
for f in json.load(open("redev.geojson"))["features"]:
    if not f.get("geometry"):
        continue
    p = f["properties"]
    plan = ALIAS.get(p["RDP_NAME"].strip(), p["RDP_NAME"].strip())
    DATE[plan] = max(DATE.get(plan) or 0, p.get("DATE") or 0)
    g = f["geometry"]
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        ext = Path(np.asarray(poly[0])[:, :2])
        _items.append((plan, (p["ZONES"] or "").strip(), p["FID"], ext, [Path(np.asarray(h)[:, :2]) for h in poly[1:]],
                       ext.get_extents()))


def hits(lon, lat):
    """All (plan, zone, fid) polygons containing the point."""
    out = []
    for plan, z, fid, ext, holes, b in _items:
        if b.x0 <= lon <= b.x1 and b.y0 <= lat <= b.y1 and ext.contains_point((lon, lat)) \
                and not any(h.contains_point((lon, lat)) for h in holes):
            out.append((plan, z, fid))
    return out


def winning(lon, lat):
    """{plan: (zone, fid)}: per plan, the most recently added district containing the point."""
    best = {}
    for plan, z, fid in hits(lon, lat):
        if plan not in best or fid > best[plan][1]:
            best[plan] = (z, fid)
    return best


def zones_at(lon, lat):
    """Winning zone names at the point, one per plan."""
    return [z for z, _ in winning(lon, lat).values()]
