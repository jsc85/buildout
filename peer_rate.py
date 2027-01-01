"""Tax per tower apartment from nearby peer towers, weighted by distance and by similar walking distance to PATH.

Used citywide in place of the ward median (first adopted for Newport, where the ward median understated the newer
waterfront towers). Per user: the drivers are nearby peers, zoning (which sets the number of homes elsewhere in the
model) and walking distance to transit. Sites with fewer than 3 towers within 1,200 m keep the ward fallback.
"""
import json, math

WALK = json.load(open("walk_dist.json"))   # key "block-lot" -> [PATH walk m, PATH station, light-rail walk m, station]
import os
PEER_HOODS = {"Newport"}                   # neighborhoods valued from nearby peers instead of the ward median
PEER_ALL = os.environ.get("PEER_ALL", "1") == "1"   # nearby peers everywhere (set PEER_ALL=0 for Newport only)
RADIUS_M = 1200      # peers considered
DIST_SCALE = 500     # weight halves roughly every 350 m of distance
WALK_SCALE = 300     # ... and every ~200 m of difference in PATH walking distance
MIN_PEERS = 3


def _xy(lon, lat):
    return lon * 111320 * math.cos(math.radians(40.72)), lat * 110540


def path_walk(block, lot):
    w = WALK.get(f"{block}-{lot}")
    return w[0] if w and w[0] is not None else None


class PeerRates:
    def __init__(self, peers):
        """peers: list of dicts with lon, lat, block, lot, addr, rate (tax per apartment)."""
        self.peers = []
        for p in peers:
            if p.get("lon") is None:
                continue
            self.peers.append(dict(p, xy=_xy(p["lon"], p["lat"]), walk=path_walk(p["block"], p["lot"])))

    def applies(self, x):
        return (PEER_ALL or x.get("hood") in PEER_HOODS) and x.get("lon") is not None

    def rate(self, x):
        """(rate, basis) or None when there are too few peers."""
        sx, sy = _xy(x["lon"], x["lat"])
        sw = path_walk(x["block"], x["lot"])
        got = []
        for p in self.peers:
            if (p["block"], p["lot"]) == (x["block"], x["lot"]):
                continue
            d = math.hypot(p["xy"][0] - sx, p["xy"][1] - sy)
            if d > RADIUS_M:
                continue
            dw = abs(p["walk"] - sw) if (p["walk"] is not None and sw is not None) else 300
            got.append((math.exp(-d / DIST_SCALE) * math.exp(-dw / WALK_SCALE), p["rate"], p))
        if len(got) < MIN_PEERS:
            return None
        got.sort(key=lambda t: t[1])
        tot = sum(w for w, _, _ in got); acc = 0.0
        for w, r, _ in got:                     # weighted median
            acc += w
            if acc >= tot / 2:
                med = r; break
        top = sorted(got, key=lambda t: -t[0])[:3]
        names = ", ".join(f'{(p["addr"] or "").title()} ${p["rate"]:,.0f}' for _, _, p in top)
        walk_s = f"{sw:,.0f} m walk to PATH" if sw is not None else "walk distance unknown"
        return med, (f"nearby towers weighted by distance and similar walk to PATH ({len(got)} peers within "
                     f"{RADIUS_M:,} m; site {walk_s}; closest matches: {names})")


# Rental towers held as condo units (lot record "COMMON AREA", no home count), missed by the per-lot peer scans.
# Apartment-unit 2026 assessment and home count from MOD IV unit records. Excluded: abated towers (VYV, 33 Park View),
# 70 Columbus (2026 roll still carries its just-ended PILOT exemption), partial assessments (18 Journal Square, Aviva)
# and buildings under 10 stories.
EXTRA_PEERS = [("9501", "23", "36 Journal Square", 755, 228924500), ("9501", "23", "104 Sip Ave", 211, 64301000),
               ("13003", "1", "90 Columbus Dr", 539, 172500000), ("13003", "1", "50 Columbus Dr", 392, 110275800),
               ("13001", "2", "100 Columbus Dr", 458, 150000000), ("11608", "1", "65 Bay St", 447, 152300000),
               ("11603", "4", "465 Washington Blvd", 281, 89400000), ("11603", "4", "475 Washington Blvd", 243, 76142200),
               ("15907", "1", "18 Park View Ave", 422, 150000000), ("15907", "3", "1 Park View Ave", 452, 178573500)]


def extra_peers(lots, rate=None):
    if rate is None:
        import sys as _s, os as _o; _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "core"))
        from params import P; rate = P["tax_rate_2026"]
    """[(ward, peer dict)] for the condo-unit rental towers above, located at their lot's centroid."""
    by = {(x["block"], x["lot"]): x for x in lots}
    out = []
    for b, l, a, u, av in EXTRA_PEERS:
        x = by.get((b, l))
        if x:
            out.append((x.get("ward"), dict(lon=x.get("lon"), lat=x.get("lat"), block=b, lot=l + "#" + a, addr=a, rate=av * rate / u)))
    return out


# Towers owned by "urban renewal" entities (so flagged as PILOT by owner name) whose 2026 MOD IV records carry no
# abatement and whose bills are full conventional taxes (PILOT ended or never applied): usable as peers.
# 20 River Court was left out at first because the city PILOT list still shows an agreement to 2030, but its 2025 and
# 2026 bills are full conventional taxes on its whole assessment ($3.99M on $150M in 2026), so it is a peer too
# (Oct 2026 audit, user-approved).
PILOT_ENDED_PEERS = {("15906", "3"), ("7302", "16"), ("15906", "5"), ("13103", "3"), ("11502", "5.03"), ("7302", "34")}
