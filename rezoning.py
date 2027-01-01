"""Rezoning upside: what each lot could pay under a plausible rezoning, minus what current zoning allows.

Benchmarks (the higher one is used):
  Transit   PATH:  <=400 m FAR 10, <=800 m FAR 6;  light rail: <=400 m FAR 6, <=800 m FAR 4
  Proven    75th-percentile 2026 tax per sq ft of land among buildings built 2005+ within 400 m (n>=4, not abated)
Floor area >= 150,000 sq ft is valued per apartment (1,000 gross sq ft each, ward tower median); smaller at the
neighborhood tax per sq ft of floor space. Inclusionary set-aside per Ch. 187 tiers: 15% in upper-income tracts, 10% elsewhere; affordable units at ~50% of market tax.
Screen: lot >= 5,000 sq ft (alone, or with the same owner's adjacent lots), built before 2000 (or vacant), paying < 40% of the benchmark tax per land sq ft;
excludes condos, streets/rail/parks/cemeteries/utilities, historic districts and parks/cemetery zones.
Adds rz_* fields to model.json records (creating records for lots not otherwise modeled)."""
import json, re, math, statistics as st, collections
import numpy as np
from scipy.spatial import cKDTree

lots = json.load(open("lots_joined.json"))
model = json.load(open("model.json"))
P = json.load(open("model_params.json"))
abated_cut = P["abated_cut"]

STATIONS = [  # name, lat, lon, kind (Wikipedia; Pavonia-Newport from its tax lot)
    ("Journal Square PATH", 40.732141, -74.063114, "PATH"), ("Grove Street PATH", 40.719671, -74.043117, "PATH"),
    ("Exchange Place PATH", 40.7162, -74.032981, "PATH"), ("Newport PATH", 40.726676, -74.034757, "PATH"),
    ("Danforth Ave", 40.6924, -74.0873, "HBLR"), ("Richard St", 40.6991, -74.0787, "HBLR"),
    ("Martin Luther King Dr", 40.7121, -74.0773, "HBLR"), ("West Side Ave", 40.7146, -74.0873, "HBLR"),
    ("Garfield Ave", 40.7105, -74.0710, "HBLR"), ("Liberty State Park", 40.7092, -74.0579, "HBLR"),
    ("Jersey Ave", 40.7151, -74.0486, "HBLR"), ("Marin Blvd", 40.7145, -74.0434, "HBLR"),
    ("Essex St", 40.7129, -74.0359, "HBLR"), ("Exchange Place", 40.7160, -74.0342, "HBLR"),
    ("Harborside", 40.7194, -74.0340, "HBLR"), ("Harsimus Cove", 40.7225, -74.0372, "HBLR"),
    ("Pavonia-Newport", 40.730567, -74.036085, "HBLR"),
]
K = math.cos(math.radians(40.72))
def xy(lat, lon): return (lon * K * 111320, lat * 110540)
st_tree = cKDTree([xy(s[1], s[2]) for s in STATIONS])
path_tree = cKDTree([xy(s[1], s[2]) for s in STATIONS if s[3] == "PATH"])
WALK = json.load(open("walk_dist.json"))   # street walking distance (m) to nearest PATH / light-rail station
hblr_tree = cKDTree([xy(s[1], s[2]) for s in STATIONS if s[3] == "HBLR"])
# sample points inside big lots (20,000 sq ft+) so transit FAR can be averaged over the lot
from matplotlib.path import Path as _P2
_rng = np.random.default_rng(7)
lot_pts = {}
for _f in json.load(open("lots.geojson"))["features"]:
    _g = _f["geometry"]
    if not _g or (_f["properties"].get("area_sqft") or 0) < 20000:
        continue
    _S = []
    for poly in ([_g["coordinates"]] if _g["type"] == "Polygon" else _g["coordinates"]):
        _r = np.array(poly[0])[:, :2]; _mn, _mx = _r.min(0), _r.max(0)
        _s = np.c_[_rng.uniform(_mn[0], _mx[0], 300), _rng.uniform(_mn[1], _mx[1], 300)]
        _S.append(_s[_P2(_r).contains_points(_s)])
    _S = np.vstack(_S) if _S else np.zeros((0, 2))
    if len(_S) < 5:
        continue
    _v = [xy(lat, lon) for lon, lat in _S]
    lot_pts[(_f["properties"]["block"], _f["properties"]["lot"])] = _v

def rate_of(x):
    s, a = x.get("stories"), x["area_sqft"]
    return x["billed"] / (a * s) if s and a and a >= 500 and x["billed"] > 0 else None
PILOT = {tuple(k.split("|")): v for k, v in json.load(open("pilot_lots.json")).items()}
def abated(x):
    if (x["block"], x["lot"]) in PILOT:   # PILOT bills aren't conventional assessments
        return True
    rt = rate_of(x); return bool(rt is not None and (x.get("yr_built") or 0) >= 1995 and rt < abated_cut)
from affordable import affordable
from wards import ward_letter
from public_rules import excluded_public
CANAL_PER_HOME = 1_950_000 / 508
PUBLIC_PILOT_RATIO = round(CANAL_PER_HOME / (7105 * (1 - 0.09 * 0.5)), 2)   # vs. regular taxes on a ~20%-affordable project
CP_HOMES = 700
CP_PER_HOME = CANAL_PER_HOME * (0.70 + 0.20 * 0.4 + 0.10 * 0.75) / (0.80 + 0.20 * 0.4)
import os as _os2
PROBE = set(json.load(open(_os2.environ["RZ_PROBE"]))) if _os2.environ.get("RZ_PROBE") else set()
_FP = json.load(open("featured_public.json"))
FEATURED_EXTRA = {tuple(k.split("-", 1)) for g, v in _FP.items() if not g.startswith("_") for k in v}
FEATURED_NJT = {tuple(k.split("-", 1)) for g, v in _FP.items() if "NJ Transit" in g for k in v}
# IZO tiers by census tract (izo/tiers.json: GEOID -> 1/2, from the city's 2021 tier map); until available,
# provisional proxy: Ward E (downtown, mostly upper-income tracts) = Tier 2, elsewhere Tier 1
import os as _os
from matplotlib.path import Path as _Path
_TIER = None
if _os.path.exists("izo/tiers.json"):
    _t = json.load(open("izo/tiers.json")); _TIER = []
    for f in json.load(open("izo/hudson_tracts.geojson"))["features"]:
        if f["properties"]["GEOID"] in _t:
            g = f["geometry"]
            for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
                _TIER.append((_Path(np.array(poly[0])[:, :2]), _t[f["properties"]["GEOID"]]))
def izo_tier(lon, lat):
    if _TIER is not None:
        for p, t in _TIER:
            if p.contains_point((lon, lat)):
                return t
        return 1
    return 2 if ward_letter(lon, lat) == "E" else 1
def pilot_built(x):
    v = PILOT.get((x["block"], x["lot"]))
    return bool(v and ((x.get("units") or 0) >= 1 or (x.get("stories") or 0) >= 3 or (v.get("start") and v["start"] <= 2025)))

# rates (same definitions as the plan model)
tower = collections.defaultdict(list); tower_all = []; tower_peers = []
floor = collections.defaultdict(list); floor_all = []
from peer_rate import PILOT_ENDED_PEERS as _PEP
for x in lots:
    if abated(x) and (x["block"], x["lot"]) not in _PEP: continue
    u, s_, b = x.get("units") or 0, x.get("stories") or 0, x.get("bldg_sqft")
    if (x.get("yr_built") or 0) >= 2000 and s_ >= 10 and u >= 50 and x["billed"] > 0:
        tower["w:" + str(x.get("ward"))].append(x["billed"] / u); tower_all.append(x["billed"] / u)
        tower_peers.append(dict(lon=x.get("lon"), lat=x.get("lat"), block=x["block"], lot=x["lot"], addr=x.get("addr"), rate=x["billed"] / u))
    if (x.get("yr_built") or 0) >= 2000 and b and b > 2000 and x["billed"] > 0 and s_:
        v = x["billed"] / b; floor[x.get("hood")].append(v); floor["w:" + str(x.get("ward"))].append(v); floor_all.append(v)
from peer_rate import extra_peers as _xp
for _w, _p in _xp(lots):   # rental towers held as condo units (see peer_rate.EXTRA_PEERS)
    tower["w:" + str(_w)].append(_p["rate"]); tower_all.append(_p["rate"]); tower_peers.append(_p)
tower_m = {k: st.median(v) for k, v in tower.items() if len(v) >= 5}; tower_city = st.median(tower_all)
floor_m = {k: st.median(v) for k, v in floor.items() if len(v) >= 8}; floor_city = st.median(floor_all)
big = collections.defaultdict(list)
for x in lots:
    if abated(x): continue
    u_ = x.get("units") or 0
    if (x.get("yr_built") or 0) >= 2010 and u_ >= 20 and x["billed"] > 0:
        big["w:" + str(x.get("ward"))].append(x["billed"] / u_)
big_m = {k: st.median(v) for k, v in big.items() if len(v) >= 10}
from peer_rate import PeerRates
PEERS = PeerRates(tower_peers)
def tower_rate(x):   # ward tower median; wards with few towers use new 20+ home buildings in the ward
    if PEERS.applies(x):   # Newport: nearby peer towers, weighted by distance and similar walk to PATH
        pr = PEERS.rate(x)
        if pr: return pr[0]
    return tower_m.get("w:" + str(x.get("ward"))) or big_m.get("w:" + str(x.get("ward"))) or tower_city
def floor_rate(x): return floor_m.get(x.get("hood")) or floor_m.get("w:" + str(x.get("ward"))) or floor_city
def far_value(x, far):
    fa = x["area_sqft"] * far
    return fa / 1000 * tower_rate(x) if fa >= 150000 else fa * floor_rate(x)

# proven-nearby: tax per land sq ft of recent buildings
proven = [x for x in lots if (x.get("yr_built") or 0) >= 2005 and x["billed"] > 0 and x["area_sqft"] >= 3000
          and not abated(x) and (x.get("bldg_desc") or "").upper() != "COMMON AREA"]
# condo buildings are a big part of recent density; include them via their common-area lots if recent
proven += [x for x in lots if (x.get("bldg_desc") or "").upper() == "COMMON AREA" and (x.get("yr_built") or 0) >= 2005 and x["billed"] > 0
           and (x["block"], x["lot"]) not in PILOT]
p_tree = cKDTree([xy(x["lat"], x["lon"]) for x in proven])
p_rate = np.array([x["billed"] / x["area_sqft"] for x in proven])

NOT_DEV = re.compile(r"ROW|STREET|MAIN STEM|2ND CLASS|SEVERAGE|SEWERAGE|SEWAGE|^PARK$|PARK$|RAILROAD|R\.R\.|TUNNEL|WALKWAY|LIGHT RAIL|PATH|SUBSTA|SUB STATION|CEMETERY|PLAYGROUND|CHURCH|SCHOOL|GOLF", re.I)
UTIL = re.compile(r"TRANSMISSION|PUBLIC SERVICE ELEC|PSE ?& ?G|ELECTRIC & GAS|WATER CO|VERIZON|MUNICIPAL UTIL|SEWERAGE AUTH", re.I)
NO_RZ_OWNER = re.compile(r"DEPT\.? OF ENV|NJDEP|N\.J\.D\.E\.P\.?(\s|$)|NEW JERSEY D\.E\.P|UNITED STATES|BOARD OF ED|BD OF ED|STATE-OPERATED SCHOOL|HOUSING AUTH|SCIENCE CENTER|MEDICAL CENTER|MED\.CENTER|UNIVERSITY|COLLEGE|SAINT PETER|NJCU", re.I)
NO_RZ_DESC = re.compile(r"SPORTS COMPLEX|ARMY|MARINE TERMINAL|HOSPITAL|STADIUM|CENTER$|COURT|JUSTICE|POLICE|FIRE ?H|LIBRARY|ADMIN", re.I)
# plan districts reserved for rail, parks or air rights
from matplotlib.path import Path as _Path
_RES = re.compile(r"RAILROAD|RAIL TRANSPORTATION|PARK|AIR RIGHTS|WATERFRONT RECREATION|OPEN SPACE|TRANSIT / OPEN", re.I)
_resv = []
for f in json.load(open("redev.geojson"))["features"]:
    if f.get("geometry") and _RES.search(f["properties"]["ZONES"] or "") and "OVERLAY" not in (f["properties"]["ZONES"] or "").upper() and "BERRY LANE" not in (f["properties"]["ZONES"] or "").upper():
        g = f["geometry"]
        for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
            _resv.append(_Path(np.array(poly[0])[:, :2]))
import districts as _D
def _winz(x): return _D.zones_at(x["lon"], x["lat"])
def reserved(x):   # judged on the winning (most recent) district where districts overlap
    return any(_RES.search(z) and "OVERLAY" not in z.upper() and "BERRY LANE" not in z.upper() for z in _winz(x))
# land currently zoned industrial: base zones, industrial plans, and industrial districts inside other plans
IND_ZONES = {"I", "PI", "Greenville Industrial", "Claremont Industrial", "Chapel Avenue Industrial Park",
             "Marine Industrial", "Tonnele Avenue Light Industrial", "Hackensack River Edge RDP"}
_ind = []
for f in json.load(open("redev.geojson"))["features"]:
    zn = (f["properties"]["ZONES"] or "")
    if f.get("geometry") and re.search(r"INDUSTRIAL|HIGH CUBE|OPEN SPACE/I", zn, re.I):
        g = f["geometry"]
        for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
            _ind.append(_Path(np.array(poly[0])[:, :2]))
# recently adopted plans with set home counts and designated developers: not rezoning candidates
# Lots left out of the rezoning view by hand (Nov 17, 2026):
#  - 15801-77.01 and 15801-73.01: city-owned leftover pieces between road beds by the Jersey Ave light rail and JCMC;
#    current zoning allows no housing and the shapes are poor building sites.
#  - 7302-3.15 (44 Park Lane North, 355 homes approved) and 7302-3.17 (62 Long Slip): approved Newport projects;
#    their value is already in the current-zoning view, so rezoning upside on top double counts.
#  - Nov 18: 158-0, a parcel-map shape with no tax record (lot "0", 36,700 sq ft between the JCMC strip and the light
#    rail), and 15801-74.02, a 1,102 sq ft sliver on Skinner Memorial Dr.
NO_RZ_LOTS = {("15801", "77.01"), ("15801", "73.01"), ("7302", "3.15"), ("7302", "3.17"), ("158", "0"), ("15801", "74.02")}
RECENT_PLANS = {"Canal Crossing", "Bayfront I", "Sixth Street Embankment"}   # Sixth Street: 2022 settlement plan (park dedication)
# substantively amended since 2022 (omnibus Ord. 22-084 not counted)
# Grand Jersey and Liberty Harbor North are kept whole (user decision), so they are not PATH-filtered
RECENT_SUBSTANTIVE = {"Powerhouse", "Caven Point", "Exchange Place North", "Morris Canal",
                      "Journal Square 2060", "Jackson Hill"}
# Where an amendment changed only part of a plan, only that part counts as recently rezoned; the rest of the plan gets
# the normal test (Nov 1). Jackson Hill: Amendment 3 (July 2026, Ord. 26-049) only widened the light-rail transit
# bonus from 1,000 to 1,750 ft of a station (compared with Amendment 2, June 2024, which concerned restaurant uses);
# its districts and heights elsewhere are unchanged. Same proxy as apply_plans.py: walking distance up to ~640 m.
def recent_part(x):
    if x["zone"] == "Jackson Hill":
        _w = WALK.get(f'{x["block"]}-{x["lot"]}')
        return bool(_w and _w[2] is not None and _w[2] <= 640)
    return True
# County Plaza (257 Cornelison Ave): county-owned parcels under the 2026 Cornelison Academy redevelopment study are kept
_CP = (40.724417, -74.060352)
# Dec 22, 2026: the office building at 257 Cornelison (12404-1) stays, so the ~700 homes go on the county's other lots
# (10901-70, -72, -78, 12305-1, -2, 12403-6; the study's own lot list isn't public). 180 Baldwin Ave (10901-65.01, -67.01)
# is a separate, privately owned site and isn't part of this.
CP_STAYS = {("12404", "1")}
def county_plaza(x):
    return (x["block"], x["lot"]) not in CP_STAYS and bool(re.search(r"HUDSON COUNTY IMPROVEMENT|COUNTY OF HUDSON", x.get("owner") or "", re.I)) and \
        math.hypot((x["lat"] - _CP[0]) * 110540, (x["lon"] - _CP[1]) * K * 111320) <= 400
CP_AREA = sum(x["area_sqft"] for x in lots if county_plaza(x))
def industrial(x):
    if county_plaza(x):
        return False
    return x["zone"] in IND_ZONES or any(re.search(r"INDUSTRIAL|HIGH CUBE|OPEN SPACE/I", z, re.I) for z in _winz(x))
OCCUPIED_OWNER = re.compile(r"\bAPTS\b|APARTMENTS|HOUS(ING|\.)?\s*CORP|SENIOR|CO-?OP", re.I)
VAC = re.compile(r"(^|[^H])VAC(ANT|\.|\s)|PARKING|PAVED", re.I)
PUBLIC = re.compile(r"CITY OF JERSEY|REDEV|HOUSING AUTH|BOARD OF ED|UNITED STATES|STATE OF N|DEPT\.? OF|N\.?J\.? TRANSIT|NEW JERSEY TRANSIT|PORT AUTH|COUNTY OF HUDSON|HUDSON COUNTY|CONRAIL|CONSOLIDATED RAIL|TURNPIKE|NJDEP", re.I)

# Same-owner assemblages (Oct 31): the 5,000 sq ft screen judges a small lot together with the adjacent lots of the
# same owner (lots sharing an edge, same owner name; the test viability.py uses), e.g. Monticello Realty's 102, 104 and
# 106-108 Monticello Ave and its other lots on block 16901. Each lot is still valued on its own area.
import viability as _via
_own = lambda o: re.sub(r"[^A-Z0-9 ]", "", (o or "").upper())[:18].strip()
_lk = {f'{x["block"]}-{x["lot"]}': x for x in lots}
_geo = {}
for _f in json.load(open("lots.geojson"))["features"]:
    _k = f'{_f["properties"]["block"]}-{_f["properties"]["lot"]}'
    if _f.get("geometry") and _k in _lk and _own(_lk[_k].get("owner")):
        _g = _f["geometry"]; _geo[_k] = [_via.to_xy(p_[0]) for p_ in ([_g["coordinates"]] if _g["type"] == "Polygon" else _g["coordinates"])]
_cell = collections.defaultdict(set)
for _k, _ps in _geo.items():
    for _r in _ps:
        for _x, _y in _r: _cell[(round(_x / 0.7), round(_y / 0.7))].add(_k)
_sh = collections.Counter()
for _ks in _cell.values():
    _ks = sorted(_ks)
    for _i in range(len(_ks)):
        for _j in range(_i + 1, len(_ks)):
            if _own(_lk[_ks[_i]].get("owner")) == _own(_lk[_ks[_j]].get("owner")): _sh[(_ks[_i], _ks[_j])] += 1
_nb = collections.defaultdict(set)
for (_a, _b), _c in _sh.items():
    if _c >= 2: _nb[_a].add(_b); _nb[_b].add(_a)
def same_owner_area(k):
    seen, fr = {k}, {k}
    while fr:
        fr = {v for u in fr for v in _nb[u]} - seen; seen |= fr
    return sum(_lk[u]["area_sqft"] for u in seen), len(seen)

by_key = {(m["block"], m["lot"]): m for m in model}
added = 0; n = 0; n_asm = 0
for x in lots:
    d = x.get("bldg_desc") or ""; o = x.get("owner") or ""
    if x["zone"] in (None, "P/O", "C") or x.get("historic"):
        continue
    if x["area_sqft"] < 5000:
        _sa, _sn = same_owner_area(f'{x["block"]}-{x["lot"]}')
        if _sa < 5000:
            continue
        _asm = True
    else:
        _asm = False
    if d.upper() == "COMMON AREA" or "CONDO" in o.upper() or NOT_DEV.search(d) or UTIL.search(o):
        continue
    probe_ = f'{x["block"]}-{x["lot"]}' in PROBE
    if (x["block"], x["lot"]) in NO_RZ_LOTS:
        continue   # lot-specific exclusions (Nov 17, 2026), see NO_RZ_LOTS
    if by_key.get((x["block"], x["lot"]), {}).get("no_rezoning"):
        continue   # lot-specific outcome already settled (e.g. Newport Pier Park)
    if not probe_ and excluded_public(o, d, x["block"], x["lot"], bool(PUBLIC.search(o)) or x["billed"] == 0):
        continue   # rail stations / right-of-way and city facilities: permanently excluded (user)
    if not (probe_ or (x["block"], x["lot"]) in FEATURED_EXTRA) and (NO_RZ_OWNER.search(o) or NO_RZ_DESC.search(d)) or x["zone"] in ("Liberty Harbor",) or (reserved(x) and (x["block"], x["lot"]) not in FEATURED_EXTRA) or industrial(x) \
            or x["zone"] in RECENT_PLANS or pilot_built(x) or affordable(x):
        continue
    # recently amended plans: keep only lots within 800 m of a PATH station (plus featured sites)
    if x["zone"] in RECENT_SUBSTANTIVE and recent_part(x) and not ((x["block"] == "15802" and x["lot"] in ("3", "4", "6", "22", "24"))) \
            and (x["block"], x["lot"]) not in FEATURED_EXTRA:
        _wk = WALK.get(f'{x["block"]}-{x["lot"]}')
        _pd = _wk[0] if _wk and _wk[0] is not None else path_tree.query(xy(x["lat"], x["lon"]))[0]
        if _pd > 800 and not __import__("os").environ.get("NO_PATH_FILTER"):
            continue
    # occupied large housing, co-ops, and approved big projects won't be redeveloped by a rezoning
    u_ = x.get("units") or 0
    if (u_ >= 50 and u_ / (x["area_sqft"] / 43560) >= 100) or (x.get("stories") or 0) >= 10 or "COOP" in d.upper() or OCCUPIED_OWNER.search(o):
        continue
    mp = re.match(r"PR(?:OP)?\.?\s*(\d+)S.*?(\d+)U", d.upper())
    if mp and (int(mp.group(1)) >= 10 or int(mp.group(2)) >= 50):
        continue
    vac = bool(VAC.search(d)) and "HVAC" not in d.upper()
    if not vac and (x.get("yr_built") or 0) >= 2000 and not ((x.get("stories") or 0) <= 2 and (x.get("units") or 0) < 5 and (x.get("yr_built") or 0) < 2016):
        continue   # recent buildings stay out, except 1-2 story non-residential uses (strip malls, restaurants)
    # transit benchmark: best of PATH and light rail at each point of the lot, averaged over the lot's area
    # PATH: FAR 10 within 400 m, high-rise FAR 8 within 800 m; light rail: FAR 6 / 4
    pts_ = lot_pts.get((x["block"], x["lot"])) or [xy(x["lat"], x["lon"])]
    pts_ = np.asarray(pts_)
    dP, iP = path_tree.query(pts_); dH, iH = hblr_tree.query(pts_)
    # walking distance along streets (walk.py) to the lot's edge, plus the straight-line depth of each point into the lot
    wk_ = WALK.get(f'{x["block"]}-{x["lot"]}')
    if wk_ and wk_[0] is not None:
        dP = wk_[0] + (dP - dP.min())
    if wk_ and wk_[2] is not None:
        dH = wk_[2] + (dH - dH.min())
    fP = np.where(dP <= 400, 10, np.where(dP <= 800, 8, 0)); fH = np.where(dH <= 400, 6, np.where(dH <= 800, 4, 0))
    fpt = np.maximum(fP, fH)
    far = round(float(fpt.mean()), 1) or None
    usesP = fP.mean() >= fH.mean()
    dist = float(dP.min() if usesP else dH.min())
    _pn = [s for s in STATIONS if s[3] == "PATH"]; _hn = [s for s in STATIONS if s[3] == "HBLR"]
    sname = _pn[int(iP[np.argmin(dP)])][0] if usesP else _hn[int(iH[np.argmin(dH)])][0]
    kind = "PATH" if usesP else "HBLR"
    t_pot = far_value(x, far) if far else 0.0
    # proven-nearby benchmark
    idx = p_tree.query_ball_point(xy(x["lat"], x["lon"]), 400)
    idx = [j for j in idx if proven[j] is not x]
    c_rate = float(np.percentile(p_rate[idx], 75)) if len(idx) >= 4 else None
    c_pot = x["area_sqft"] * c_rate if c_rate else 0.0
    ac_ = x["area_sqft"] / 43560   # big sites need streets and open space: 100% buildable to 2 acres, 60% from 5 acres
    net = 1.0 if ac_ <= 2 else (0.6 if ac_ >= 5 else 1.0 - 0.4 * (ac_ - 2) / 3)
    # Inclusionary Zoning Ordinance (Ch. 187): Tier 2 (upper-income tracts, >=120% AMI) 15% on-site; Tier 1 10%
    # (15% with a tax abatement; 20% if state-funded). Affordable units ~50% of market tax.
    tier_ = izo_tier(x["lon"], x["lat"])
    aff_share = 0.15 if tier_ == 2 else 0.10
    rz = max(t_pot, c_pot) * net * (1 - aff_share * 0.5)
    # site-specific assumptions (user): public land deals get 20% affordable and a PILOT. PILOT level from the one known local
    # deal (Canal Crossing 880-900 Garfield: ~$1.95M/yr for 508 homes, ~20% affordable) = ~57% of regular taxes.
    site_note = None; pilot_site = False
    key_ = (x["block"], x["lot"])
    if key_[0] == "15802" and key_[1] in ("3", "4", "6", "22", "24"):
        rz = rz / (1 - aff_share * 0.5) * 0.88 * (1 - 0.25) * PUBLIC_PILOT_RATIO; pilot_site = True   # RFQ/P: 20% affordable (50% of market tax) + 10% workforce (80%)
        site_note = (f"park-and-ride: 20% affordable and 10% workforce homes; 25% of floor area kept as commuter/residential parking; PILOT at "
                     f"~{PUBLIC_PILOT_RATIO:.0%} of regular taxes (Canal Crossing comparable)")
    elif county_plaza(x):
        # Hudson County's plan (2025-26 reporting): up to ~700 homes at County Plaza, ~30% affordable (20% lower-income,
        # 10% middle), ~1,700 parking spaces, part of the site as parkland; state tax credits sought -> PILOT assumed
        rz = CP_HOMES * CP_PER_HOME * x["area_sqft"] / CP_AREA; pilot_site = True
        site_note = (f"County Plaza: county plan of ~{CP_HOMES} homes around the offices at 257 Cornelison, which stay (30% affordable, ~1,700 parking spaces, parkland) "
                     f"spread by lot area; PILOT ~${CP_PER_HOME:,.0f} per home (Canal Crossing comparable)")
    elif key_ in FEATURED_NJT:
        rz = rz / (1 - aff_share * 0.5) * 0.90 * PUBLIC_PILOT_RATIO; pilot_site = True
        site_note = f"NJ Transit land: 20% affordable; PILOT at ~{PUBLIC_PILOT_RATIO:.0%} of regular taxes (Canal Crossing comparable)"
    if rz <= 0:
        continue
    bench_rate = rz / x["area_sqft"]
    if x["billed"] / x["area_sqft"] >= 0.4 * bench_rate:
        continue
    m = by_key.get((x["block"], x["lot"]))
    if m is None:
        m = {"block": x["block"], "lot": x["lot"], "addr": x.get("addr"), "owner": o, "bldg_desc": d,
             "hood": x.get("hood"), "ward": x.get("ward"), "zone": x["zone"], "zone_name": x["zone_name"],
             "redev": x["redev"], "zone_link": x["zone_link"], "historic": None, "area_sqft": x["area_sqft"],
             "billed": x["billed"], "stories": x.get("stories"), "units": x.get("units"), "yr_built": x.get("yr_built"),
             "vacant": vac, "lon": x["lon"], "lat": x["lat"], "cap_stories": None, "cap_stories_hist": None,
             "cap_basis": "current zoning allows no housing or no growth here", "rate": None, "rate_basis": None,
             "potential": round(x["billed"]), "potential_hist": round(x["billed"]), "potential_bonus": round(x["billed"]),
             "gap": 0, "gap_hist": 0, "gap_bonus": 0, "category": "built out / recent",
             "exempt_now": x["billed"] == 0, "public_owner": bool(PUBLIC.search(o)), "abated_likely": False}
        model.append(m); by_key[(x["block"], x["lot"])] = m; added += 1
    if county_plaza(x):
        cur_allowed = x["billed"]          # county's own plan replaces what current zoning would allow
    elif pilot_site and not m.get("pilot_assumed"):
        cur_allowed = max((m.get("potential_hist") or 0) * PUBLIC_PILOT_RATIO, x["billed"])
    else:
        cur_allowed = max(m.get("potential_hist") or 0, x["billed"])
    up = max(0.0, rz - cur_allowed)
    if up <= 0:
        continue
    basis = []
    if far: basis.append(f"FAR {far:g} (averaged over the lot) near {sname} ({kind}), {dist:,.0f} m walk at closest")
    if c_rate: basis.append(f"nearby recent buildings pay ${c_rate:,.0f}/land sq ft (75th pct, {len(idx)} within 400 m)")
    m.update({"rz_potential": round(rz), "rz_upside": round(up), "rz_station": sname, "rz_dist_m": round(float(dist)),
              "rz_basis": ("transit" if t_pot >= c_pot else "proven nearby") + ": " + "; ".join(basis) + (f"; {site_note}" if site_note else f"; inclusionary Tier {tier_}: {round(aff_share * 100)}% affordable"),
              "rz_public": bool(PUBLIC.search(o)) or x["billed"] == 0, "rz_vacant": vac,
              # known rezoning candidates on public land: shown with private sites in the rezoning view
              "rz_featured": (x["block"] == "15802" and x["lot"] in ("3", "4", "6", "22", "24")) or county_plaza(x)
                             or (x["block"], x["lot"]) in FEATURED_EXTRA})
    if _asm:
        m["rz_basis"] += f"; under 5,000 sq ft alone: counted with the same owner's adjacent lots ({_sn} lots, {_sa:,.0f} sq ft)"
        n_asm += 1
    n += 1
json.dump(model, open("model.json", "w"))
print(f"  small lots counted with the same owner's adjacent lots: {n_asm}")
priv = [m for m in model if m.get("rz_upside") and (not m["rz_public"] or m.get("rz_featured"))]
pub = [m for m in model if m.get("rz_upside") and m["rz_public"] and not m.get("rz_featured")]
print(f"rezoning candidates {n:,} (new records {added}); private upside ${sum(m['rz_upside'] for m in priv)/1e6:,.0f}M on {len(priv):,} lots; public ${sum(m['rz_upside'] for m in pub)/1e6:,.0f}M on {len(pub)} lots")
for m in sorted(priv + pub, key=lambda m: -m["rz_upside"])[:20]:
    print(f"  {m['rz_upside']/1e6:5.1f}M {m['area_sqft']/43560:5.2f}ac {str(m['addr'])[:24]:24} {str(m['zone'])[:20]:20} pub={m['rz_public']} cur={m['category'][:6]} | {m['rz_basis'][:90]}")
