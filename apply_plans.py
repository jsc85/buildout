import os
"""Apply each plan's own limits (plan_rules.json) to lots in six redevelopment plans.

Lots are matched to a plan's sub-district by centroid (redev.geojson). Potential tax:
  stories / stories_by_lot : lot area x stories x neighborhood rate per land-sq-ft-story (same as base zones)
  far / far_by_lot         : lot area x FAR x neighborhood tax per sq ft of floor area
  homes_per_acre           : acres x homes per acre x neighborhood tax per new home
  capacity                 : plan's remaining homes spread over developable lots by land area
  frozen                   : no growth; none: no housing / not developable
"""
import sys as _csys, os as _cos; _csys.path.insert(0, _cos.path.join(_cos.path.dirname(_cos.path.abspath(__file__)), "core"))   # shared core
from approved import not_started as _not_started
import json, re, statistics as st, shutil, os, collections
import numpy as np
from matplotlib.path import Path

if not os.path.exists("model_v1.json"):
    shutil.copy("model.json", "model_v1.json")
base_model = json.load(open("model_v1.json"))
lots = json.load(open("lots_joined.json"))
P = json.load(open("model_params.json"))
R = json.load(open("plan_rules.json"))
R["Moris Canal"]["Berry Lane Park - North"] = {"kind": "stories", "stories": 17, "note": "17 stories / 190 ft"}
abated_cut = P["abated_cut"]
PLANS = [k for k in R if not k.startswith("_")]
# plans defined by tax block (zoning polygon too coarse): reassign those lots to the plan
BLOCK_PLAN = {b: p for p in PLANS for b in R[p].get("_blocks", [])}
override_keys = set()
for x in lots:
    if x["block"] in BLOCK_PLAN:
        x["zone"] = BLOCK_PLAN[x["block"]]; x["redev"] = True; x["historic"] = None
        override_keys.add((x["block"], x["lot"]))
    elif x["zone"] in BLOCK_PLAN.values():
        x["zone"] = "__outside_plan_blocks__"
GIS_NAME = {"Moris Canal": "Morris Canal", "M (Medical)": "M", "Powerhouse Arts District": "Powerhouse", "Newark Avenue Downtown": "Newark Ave RDP", "Garfield Avenue": "Garfield Ave"}  # zoning layer spelling
ALIAS = {"Morris Canal": "Moris Canal"}       # district layer has both spellings

# ------------------------------------------------------------------ geometry
def rings(g):
    return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]


items = []
for f in json.load(open("redev.geojson"))["features"]:
    p = f["properties"]
    if not f.get("geometry"):
        continue
    plan = ALIAS.get(p["RDP_NAME"].strip(), p["RDP_NAME"].strip())
    if plan not in R:
        continue
    for poly in rings(f["geometry"]):
        ext = Path(np.asarray(poly[0])[:, :2])
        holes = [Path(np.asarray(h)[:, :2]) for h in poly[1:]]
        items.append((plan, p["ZONES"].strip(), ext, holes, ext.get_extents()))


import districts as _D
def district_of(plan, lon, lat, near_m=0):
    # overlapping districts of one plan: the most recently added polygon wins (districts.py)
    w_ = _D.winning(lon, lat).get(plan)
    if w_:
        return w_[0]
    if near_m:
        # centroid falls in a gap of the district layer: take the nearest district boundary within near_m metres
        best = None
        for pl, z, ext, holes, b in items:
            if pl != plan:
                continue
            v = ext.vertices
            dx = (v[:, 0] - lon) * 111320 * 0.7577; dy = (v[:, 1] - lat) * 110540
            d = float(np.sqrt(dx * dx + dy * dy).min())
            if d <= near_m and (best is None or d < best[0]):
                best = (d, z)
        return best[1] if best else None
    return None


# ------------------------------------------------------------------ PILOT projects
# 2025 city PILOT list matched to lots, plus lots owned by "Urban Renewal" entities (pilot/flag.py)
WALKD = json.load(open("walk_dist.json"))
from peer_rate import PILOT_ENDED_PEERS as _PEP
PILOT = {tuple(k.split("|")): v for k, v in json.load(open("pilot_lots.json")).items()}
def is_pilot(x):
    return (x["block"], x["lot"]) in PILOT
def pilot_built(x):
    v = PILOT.get((x["block"], x["lot"]))
    if not v:
        return False
    return bool((x.get("units") or 0) >= 1 or (x.get("stories") or 0) >= 3 or (v.get("start") and v["start"] <= 2025))


# ------------------------------------------------------------------ rates
def rate_of(x):
    s, a = x.get("stories"), x["area_sqft"]
    if not s or not a or a < 500 or x["billed"] <= 0:
        return None
    return x["billed"] / (a * s)


def med_by(samples, minn):
    return {k: st.median(v) for k, v in samples.items() if len(v) >= minn}


story_h = {k: v[0] for k, v in P["hood_rate"].items()}
story_w = {k: v[0] for k, v in P["ward_rate"].items()}
floor_s = collections.defaultdict(list); unit_s = collections.defaultdict(list); floor_all = []; unit_all = []
for x in lots:
    rt = rate_of(x)
    if rt is not None and (x.get("yr_built") or 0) >= 1995 and rt < abated_cut:
        continue
    if is_pilot(x):
        continue   # PILOT lots: tax bill is not a conventional assessment
    b, u = x.get("bldg_sqft"), x.get("units") or 0
    if (x.get("yr_built") or 0) >= 2000 and b and b > 2000 and x["billed"] > 0 and x.get("stories"):
        v = x["billed"] / b
        floor_s[x.get("hood")].append(v); floor_s["w:" + str(x.get("ward"))].append(v); floor_all.append(v)
    # under $2,000 a home is a partial first-year assessment or an abatement, not a full bill (e.g. 316-322 Barrow St, 2025)
    if (x.get("yr_built") or 0) >= 2010 and u >= 20 and x["billed"] >= 2000 * u:
        v = x["billed"] / u
        unit_s[x.get("hood")].append(v); unit_s["w:" + str(x.get("ward"))].append(v); unit_all.append(v)
floor_m, unit_m = med_by(floor_s, 8), med_by(unit_s, 5)
# small new buildings (2-19 homes, built 2010+): tax per home, for small approved projects (Oct 2026, 26 Bright St)
small_s = collections.defaultdict(list)
for x in lots:
    u = x.get("units") or 0
    if (x.get("yr_built") or 0) >= 2010 and 2 <= u < 20 and x["billed"] >= 2000 * u and not is_pilot(x):
        v = x["billed"] / u
        small_s[x.get("hood")].append(v); small_s["w:" + str(x.get("ward"))].append(v); small_s["city"].append(v)
small_m = med_by(small_s, 5)
small_rate = lambda x: pick(x, small_m, small_m, small_m.get("city", 6500))
# towers: tax per apartment in buildings of 10+ stories and 50+ units built 2000+, not likely abated
tower_s = collections.defaultdict(list); tower_all = []; tower_peers = []
for x in lots:
    u, s_ = x.get("units") or 0, x.get("stories") or 0
    if (x.get("yr_built") or 0) >= 2000 and s_ >= 10 and u >= 50 and x["billed"] > 0 and (not is_pilot(x) or (x["block"], x["lot"]) in _PEP):
        rt = rate_of(x)
        if rt is not None and rt < abated_cut:
            continue
        v = x["billed"] / u
        tower_s["w:" + str(x.get("ward"))].append(v); tower_all.append(v)
        tower_peers.append(dict(lon=x.get("lon"), lat=x.get("lat"), block=x["block"], lot=x["lot"], addr=x.get("addr"), rate=v))
from peer_rate import extra_peers as _xp, PILOT_ENDED_PEERS as _PEP
for _w, _p in _xp(lots):   # rental towers held as condo units (see peer_rate.EXTRA_PEERS)
    tower_s["w:" + str(_w)].append(_p["rate"]); tower_all.append(_p["rate"]); tower_peers.append(_p)
tower_m = med_by(tower_s, 5)
from peer_rate import PeerRates, PEER_HOODS as _PH
PEERS = PeerRates(tower_peers)
tower_city = st.median(tower_all)
GSF_PER_UNIT = 1000
TOWER_MIN_SF = 150000
# wards with too few new towers (A and B): fall back to the ward's median tax per home in new 20+ home buildings,
# not the citywide tower median, which is dominated by downtown and Newport
big_s = collections.defaultdict(list)
for x in lots:
    u_ = x.get("units") or 0
    if (x.get("yr_built") or 0) >= 2010 and u_ >= 20 and x["billed"] > 0 and not is_pilot(x):
        rt_ = rate_of(x)
        if rt_ is not None and rt_ < abated_cut:
            continue
        big_s["w:" + str(x.get("ward"))].append(x["billed"] / u_)
big_m = med_by(big_s, 10)
def tower_rate(x):
    if PEERS.applies(x):
        pr = PEERS.rate(x)
        if pr:
            return pr
    w = tower_m.get("w:" + str(x.get("ward")))
    if w:
        return w, "ward"
    b = big_m.get("w:" + str(x.get("ward")))
    return (b, "ward, new 20+ home buildings") if b else (tower_city, "city")
TOWER_COVERAGE = 0.65
COMMERCIAL_RATE = 4.78   # median 2026 tax per sq ft, commercial buildings with recorded floor area (n=27); mall ~$4.30
def stories_potential(x, a, stories, senior=False, a_site=None):
    """Tower-scale buildings zoned by stories: floor area = lot x stories x 65% average coverage, valued per apartment.
    a_site: area of the assembled development lot, when the lot is valued as part of one (tower test uses the site)."""
    fa = a * stories * TOWER_COVERAGE
    if stories >= 10 and max(fa, (a_site or 0) * stories * TOWER_COVERAGE) >= TOWER_MIN_SF and not senior:
        tr, tb = tower_rate(x)
        return fa / GSF_PER_UNIT * tr, tr, f"tax per tower apartment ({tb}); {stories} stories x 65% coverage, {GSF_PER_UNIT:,} sq ft per apartment"
    sr, sb = story_rate(x)
    return a * stories * sr, sr, sb


def far_potential(x, a, far, a_site=None):
    """Tower-scale floor area is valued as apartments; smaller buildings at the floor-area rate."""
    fa = a * far
    if max(fa, (a_site or 0) * far) >= TOWER_MIN_SF:
        tr, tb = tower_rate(x)
        return fa / GSF_PER_UNIT * tr, tr, f"tax per tower apartment ({tb}), {GSF_PER_UNIT:,} gross sq ft per apartment"
    fr, fb = floor_rate(x)
    return fa * fr, fr, f"tax per sq ft of new floor space ({fb})"
floor_city, unit_city = st.median(floor_all), st.median(unit_all)


def pick(x, table, wtable, city):
    if x.get("hood") in table:
        return table[x["hood"]], "neighborhood"
    w = wtable.get("w:" + str(x.get("ward"))) if wtable is not None else None
    if w is not None:
        return w, "ward"
    return city, "city"


story_rate = lambda x: (story_h[x["hood"]], "neighborhood") if x.get("hood") in story_h else \
    ((story_w[x["ward"]], "ward") if x.get("ward") in story_w else (P["city_rate"], "city"))
floor_rate = lambda x: pick(x, floor_m, floor_m, floor_city)
unit_rate = lambda x: pick(x, unit_m, unit_m, unit_city)

# ------------------------------------------------------------------ classification (same as main model)
VACANT_RE = re.compile(r"(^|[^H])VAC(ANT|\.|\s)|PARKING|PAVED (LOT|PARK)|^VAC", re.I)
NOT_DEV = re.compile(r"ROW|STREET|MAIN STEM|2ND CLASS|SEVERAGE|SEWERAGE|SEWAGE|^PARK$|RAILROAD|R\.R\.|TUNNEL VENT|WALKWAY|LIGHT RAIL|PATH STATION|ELECTRIC SUBSTA", re.I)
PUBLIC_RE = re.compile(
    r"CITY OF JERSEY|JERSEY CITY REDEV|J\.?C\.? REDEV|HOUSING AUTH|BOARD OF ED|BD OF ED|UNITED STATES|"
    r"STATE OF N|N\.?J\.? TRANSIT|NJ TRANSIT|NEW JERSEY TRANSIT|PORT AUTH|COUNTY OF HUDSON|HUDSON COUNTY|"
    r"TRANSIT CORP|CONRAIL|CONSOLIDATED RAIL|PATH|TURNPIKE|DEPT OF TRANS|MUNICIPAL UTIL", re.I)


UTIL_OWNER = re.compile(r"TRANSMISSION|PUBLIC SERVICE ELEC|PSE ?& ?G|ELECTRIC & GAS|WATER CO|VERIZON|MUNICIPAL UTIL", re.I)


def is_vac(x):
    d = (x.get("bldg_desc") or "")
    return bool(VACANT_RE.search(d)) and "HVAC" not in d.upper()


def is_condo(x):
    return (x.get("bldg_desc") or "").upper() == "COMMON AREA" or "CONDO" in (x.get("owner") or "").upper()


def rec_of(x, plan, dist):
    return {
        "block": x["block"], "lot": x["lot"], "addr": x.get("addr"), "owner": x.get("owner"),
        "bldg_desc": x.get("bldg_desc"), "hood": x.get("hood"), "ward": x.get("ward"),
        "zone": x["zone"], "zone_name": x["zone_name"], "redev": x["redev"], "zone_link": x["zone_link"],
        "district": dist, "historic": x["historic"], "area_sqft": x["area_sqft"], "billed": x["billed"],
        "stories": x.get("stories"), "units": x.get("units"), "yr_built": x.get("yr_built"),
        "vacant": is_vac(x), "lon": x["lon"], "lat": x["lat"],
        "exempt_now": x["billed"] == 0, "public_owner": bool(PUBLIC_RE.search(x.get("owner") or "")),
        "abated_likely": False,
    }


def lookup(table, a):
    for mx, v in table:
        if a <= mx:
            return v
    return table[-1][1]


# Journal Square corner-lot bonuses (Map 3, georeferenced): lot -> bonus letters
CORNER = json.load(open("jsq_corner_lots.json")) if __import__("os").path.exists("jsq_corner_lots.json") else {}
def corner_stories(zone_dist, a, letters):
    """Max stories with corner bonuses A/B/C (Tables 10-12) plus E (+2 for public parking)."""
    T = {  # (max lot sf, {letter: stories})
        "Zone 4 - Neighborhood Mixed Use": [(4999, {"A": 5, "B": 5, "C": 5}), (7499, {"A": 8, "B": 6, "C": 6}), (9500, {"A": 8, "B": 8, "C": 6}), (1e12, {"A": 12, "B": 8, "C": 6})],
        "Zone 4a -Community Mixed Use": [(4999, {}), (7499, {"A": 8, "B": 6, "C": 6}), (9500, {"A": 8, "B": 8, "C": 6}), (1e12, {"A": 12, "B": 8, "C": 6})],
        "Zone 5 - Commercial Main Street": [(4999, {"A": 5, "B": 5, "C": 5}), (7499, {"A": 6, "B": 6, "C": 6}), (9500, {"A": 8, "B": 8, "C": 6}), (1e12, {"A": 12, "B": 8, "C": 6})],
    }.get(zone_dist)
    if not T:
        return None
    row = next(r for mx, r in T if a <= mx)
    best = max([row.get(L, 0) for L in letters if L in "ABC"] or [0])
    return best or None

# ------------------------------------------------------------------ apply
plan_zone = {GIS_NAME.get(p, p): p for p in PLANS}
base_by_key = {(m["block"], m["lot"]): m for m in base_model}
out = [m for m in base_model if m["zone"] not in plan_zone and (m["block"], m["lot"]) not in override_keys]
report = collections.defaultdict(lambda: collections.Counter())
gap_by = collections.defaultdict(float)

# capacity plans: remaining homes and developable area
cap_info = {}
for p in PLANS:
    r = R[p].get("*")
    if r and r["kind"] == "capacity":
        L = [x for x in lots if x["zone"] == GIS_NAME.get(p, p)]
        exo = re.compile(r["exclude_owner"], re.I) if r.get("exclude_owner") else None
        exl = {tuple(t) for t in r.get("exclude_lots", [])}
        dev = [x for x in L if not NOT_DEV.search(x.get("bldg_desc") or "") and (x.get("yr_built") or 0) < 2000
               and x["area_sqft"] >= 500 and not is_condo(x)
               and not (exo and exo.search(x.get("owner") or "")) and (x["block"], x["lot"]) not in exl]
        existing = 0 if r.get("replace_existing") else sum(x.get("units") or 0 for x in L)
        print(p, "developable acres", round(sum(x["area_sqft"] for x in dev) / 43560, 1), "existing homes", existing)
        cap_info[p] = {"remaining": max(0, r["homes"] - existing), "dev_area": sum(x["area_sqft"] for x in dev),
                       "dev": {id(x) for x in dev}, "existing": existing}
        # block-level home counts, when the plan's block map has been georeferenced (blockgeo.py)
        bf = f"blocksplit_{GIS_NAME.get(p, p).replace(' ', '_')}.json"
        if os.path.exists(bf):
            B = json.load(open(bf)); devkeys = {f'{x["block"]}-{x["lot"]}' for x in dev}
            lot_h = collections.defaultdict(float); lot_b = collections.defaultdict(list); placed = 0
            for b, sh in B["blocks"].items():
                hb = B["homes"].get(b, 0)
                d_ = {k: v for k, v in sh.items() if k in devkeys}
                if not hb or not d_:
                    continue
                # share the block's homes by area among ALL lots it covers: homes on lots that are already approved,
                # built or not developable stay there, rather than being pushed onto the developable neighbours
                tot_ = sum(sh.values()); placed += hb * sum(d_.values()) / tot_
                for k, v in d_.items():
                    lot_h[k] += hb * v / tot_; lot_b[k].append(b)
            f_ = min(1.0, cap_info[p]["remaining"] / placed) if placed else 1.0
            cap_info[p]["blocks"] = {k: v * f_ for k, v in lot_h.items()}; cap_info[p]["lot_blocks"] = dict(lot_b)
            print(f"  {p}: block map placed {placed:,} homes on developable lots (scale {f_:.2f}), georef error ~{B['err_m']:.0f} m")

# Journal Square 2060 lot-size tables (Tables 7-10) apply to the development lot, and towers there are built on
# assembled lots (user feedback, Oct 2026: valuing each small lot alone concentrated the value on the few big lots).
# A lot that could be assembled gets the height for the combined area of the assemblable lots in its block and
# district: older (pre-2000), 5 stories or less, under 20 homes, not a condo, PILOT project or street/rail land.
# The assembly discount for lots of several owners is applied later (viability, x0.75).
JSQ_ASM = collections.defaultdict(float); JSQ_ASM_N = collections.Counter(); _jsq_dist = {}
def _assemblable(x):
    return ((x.get("yr_built") or 0) < 2000 and (x.get("stories") or 0) <= 5 and (x.get("units") or 0) < 20
            and not is_condo(x) and not NOT_DEV.search(x.get("bldg_desc") or "") and x["area_sqft"] >= 500
            and (x["block"], x["lot"]) not in PILOT and not _not_started_bld(x))
def _not_started_bld(x):
    return False
# Districts the plan text assigns by block and lot (Oct 2026 audit of the district layer against plan text). Where the
# layer disagrees, the text of the current amendment wins: Morris Canal Amendment 41 (Feb 2025) puts all of Block 17202
# in Mixed Use - C ("The Junction"; the layer has lots 4, 8 and 10 in Mixed Use - E) and Block 15401 Lots 12-25 in
# Mixed Use - F (the layer leaves lot 13 in an old Industrial - A polygon).
TEXT_DISTRICT = {("Moris Canal", "17202", "*"): "Mixed Use - C"}
TEXT_DISTRICT.update({("Moris Canal", "15401", str(l)): "Mixed Use - F" for l in range(12, 26)})
ASM_PLANS = {"Journal Square 2060", "Jackson Hill", "Enos Jones"}   # plans with lot-size height tables
for x in lots:
    if plan_zone.get(x["zone"]) not in ASM_PLANS or x.get("lon") is None:
        continue
    _p = plan_zone[x["zone"]]
    d_ = district_of(_p, x["lon"], x["lat"], near_m=40 if _p == "Jackson Hill" else 0)
    _jsq_dist[(x["block"], x["lot"])] = d_
    if d_ and _assemblable(x):
        JSQ_ASM[(x["block"], d_)] += x["area_sqft"]; JSQ_ASM_N[(x["block"], d_)] += 1
def jsq_lot_area(x, dist, a):
    """Area used for Journal Square's lot-size tables: the block's assemblable area when this lot can be assembled."""
    if plan_zone.get(x["zone"]) not in ASM_PLANS or not dist or not _assemblable(x):
        return a, 0
    tot = JSQ_ASM.get((x["block"], dist), 0)
    return (max(a, tot), JSQ_ASM_N.get((x["block"], dist), 1) - 1) if tot > a else (a, 0)

for x in lots:
    z = x["zone"]
    if z not in plan_zone:
        continue
    p = plan_zone[z]
    rules = R[p]
    asm_note = ""
    if rules.get("_lot_rules", {}).get(f'{x["block"]}-{x["lot"]}'):
        dist, rule = None, rules["_lot_rules"][f'{x["block"]}-{x["lot"]}']
    elif "*" in rules:
        dist, rule = None, rules["*"]
    elif p == "Liberty Harbor North":
        # Tidewater Basin District: the bottom row of blocks along the basin, west of Marin Blvd
        dist = "Tidewater Basin District" if (x["lat"] < 40.7133 and x["lon"] < -74.0440) else "Main"
        # net FAR applies to the new subdivided blocks (15803-15810); old, unsubdivided parcels are gross land
        subdivided = x["block"] in {"15803", "15804", "15805", "15806", "15807", "15808", "15809", "15810"}
        rule = rules.get(dist) if subdivided else rules.get("Tidewater gross" if dist.startswith("Tidewater") else "Main gross")
    elif p == "Route 440 - Culver":
        # Zone Map (Map 5): High-Rise strip along Route 440, Mid-Rise A townhouse blocks, Mid-Rise B between
        dist = "High-Rise" if x["lon"] <= -74.0945 else ("Mid-Rise A" if x["block"] in ("21801", "22101", "22102") else "Mid-Rise B")
        rule = rules.get(dist)
    else:
        dist = TEXT_DISTRICT.get((p, x["block"], x["lot"].split(".")[0])) or TEXT_DISTRICT.get((p, x["block"], "*")) \
            or district_of(p, x["lon"], x["lat"], near_m=40 if p == "Jackson Hill" else 0)
        if dist is None:   # centroid in a gap of the district layer (Oct 2026 audit): nearest district within 80 m
            dist = district_of(p, x["lon"], x["lat"], near_m=80)
        rule = rules.get(dist)
        addr = (x.get("addr") or "").upper()
        # Morris Canal: heights vary by street frontage (Amendment 41)
        if p == "Moris Canal" and dist == "TOD West":
            if x["block"] in ("19004",) and x["lot"] in ("36", "37", "1", "2", "3", "4", "5") or (x["block"], x["lot"]) == ("15802", "37"):
                st_ = (5, "5 stories / 55 ft, 110 homes/acre (Block 19004 & 15802 lot 37)")
            elif "JOHNSTON" in addr and x["block"] == "15802":
                st_ = (14, "14 stories / 150 ft along Johnston Ave (Block 15802)")
            elif "JOHNSTON" in addr or "MAPLE" in addr:
                st_ = (8, "8 stories / 90 ft along Johnston Ave or Maple St")
            elif "GARABRANT" in addr:
                st_ = (6, "6 stories / 75 ft plus setback penthouse along Garabrant St")
            elif "MONITOR" in addr or "PINE" in addr:
                st_ = (5, "5 stories / 65 ft plus setback penthouse along Monitor or Pine St")
            else:
                st_ = (8, "8 stories typical")
            rule = {"kind": "stories", "stories": st_[0], "note": st_[1]}
        elif p == "Jackson Hill" and dist == "Neighborhood Mixed Use":
            # Amendment 3 (2026): transit proximity table for lots within 1,750 ft of a light rail station
            # (walking distance up to ~640 m as a proxy for 1,750 ft straight-line)
            _w = WALKD.get(f'{x["block"]}-{x["lot"]}')
            if _w and _w[2] is not None and _w[2] <= 640:
                rule = {"kind": "stories_by_lot", "table": [[8999, 6], [1e12, 8]],
                        "note": f"Zone 1 transit proximity table (within 1,750 ft of {_w[3]} light rail): 6 stories under 9,000 sq ft, 8 above (Table 1.2)"}
        elif p == "Moris Canal" and dist == "TOD South" and "PINE" in addr:
            rule = {"kind": "stories", "stories": 4, "note": "4 stories / 45 ft fronting Pine St"}
        # Powerhouse Arts Theater overlay: tower heights by block (towers on at most 50% of the block above an 80 ft base)
        if p == "Powerhouse Arts District" and dist and "Arts The" in dist:
            if x["block"] == "11505":
                rule = {"kind": "far", "far": 18.6, "note": "Arts Theater overlay, Block 11505: 80 ft base, tower to 300 ft (about FAR 18.6)"}
            elif x["block"] == "11506":
                rule = {"kind": "far", "far": 23, "note": "Arts Theater overlay, Block 11506: 80 ft base, towers to 350-395 ft (about FAR 23)"}
            elif x["block"] == "11509":
                rule = {"kind": "far", "far": 10.8, "note": "Arts Theater overlay, Block 11509: 125 ft (about FAR 10.8)"}
        if rule is None and rules.get("_partial"):
            # district not covered by the rules: keep the main model's estimate for this lot
            bm = base_by_key.get((x["block"], x["lot"]))
            if bm:
                out.append(bm)
            report[p]["kept estimate"] += 1
            continue
        if rule is None:
            report[p]["no district"] += 1
            continue
    report[p]["lots"] += 1
    rec = rec_of(x, p, dist)
    desc = x.get("bldg_desc") or ""
    k = rule["kind"]
    src = R[p]["_source"]
    basis = f"{rule['note']} ({dist + ', ' if dist else ''}{src})"
    cur = 0.0 if rec["vacant"] else x.get("stories")

    lot_specific = bool(rules.get("_lot_rules", {}).get(f'{x["block"]}-{x["lot"]}'))
    if k == "none" or (not lot_specific and (NOT_DEV.search(desc) or UTIL_OWNER.search(x.get("owner") or ""))):
        report[p]["no housing / not developable"] += 1
        continue
    if k != "capacity" and not lot_specific and (is_condo(x) or x["area_sqft"] < 500):
        report[p]["condo or sliver"] += 1
        continue

    a = x["area_sqft"]
    cap_st = None
    if k == "capacity":
        ci = cap_info[p]
        if id(x) not in ci["dev"]:
            report[p]["recent / not developable"] += 1
            continue
        ut, ub = unit_rate(x)
        if "blocks" in ci:
            homes = ci["blocks"].get(f'{x["block"]}-{x["lot"]}', 0.0)
            bl_ = ", ".join(ci["lot_blocks"].get(f'{x["block"]}-{x["lot"]}', [])) or "none (park, street or built block)"
            basis = f"{rule['note']}; block-by-block unit counts, plan block(s) {bl_}: about {homes:,.0f} homes ({src})"
        else:
            homes = a / ci["dev_area"] * ci["remaining"]
            basis = f"{rule['note']}: {ci['remaining']:,} left, this lot's share about {homes:,.0f} ({src})"
        if PEERS.applies(x) and homes * GSF_PER_UNIT >= TOWER_MIN_SF:   # tower-scale share: nearby peer towers
            ut, ub = tower_rate(x); ub = f"tower apartment, {ub}"
        pot = homes * ut
        rate, rb = ut, f"tax per new home ({ub})"
        util = 0.0 if rec["vacant"] or not x.get("stories") else None
    elif k == "fixed_homes":
        rate, rb = unit_rate(x)
        rb = f"tax per new home ({rb})"
        if PEERS.applies(x) and rule["homes"] * GSF_PER_UNIT >= TOWER_MIN_SF:   # tower-scale: nearby peer towers
            rate, rb = tower_rate(x); rb = f"tax per tower apartment ({rb})"
        pot = rule["homes"] * rate
        util = 0.0 if rec["vacant"] else (x["billed"] / pot if pot else 1)
    elif k == "fixed":
        rate, rb = rule["tax_per_home"], rule.get("rate_basis", "tax per new townhome (Greenville area)")
        pot = rule["homes"] * rate
        util = 0.0 if rec["vacant"] else (x["billed"] / pot if pot else 1)
    elif k == "frozen":
        pot, rate, rb, util = x["billed"], None, "existing building", 1.0
    elif k in ("stories", "stories_by_lot"):
        a_tab, n_asm = jsq_lot_area(x, dist, a) if k == "stories_by_lot" else (a, 0)
        cap_st = rule["stories"] if k == "stories" else lookup(rule["table"], a_tab)
        if n_asm and lookup(rule["table"], a_tab) > lookup(rule["table"], a):
            asm_note = f"; height for the {a_tab:,.0f} sq ft that could be assembled with {n_asm} older lot(s) on this block ({lookup(rule['table'], a)} stories alone)"
        else:
            asm_note = ""
        if rule.get("no_housing"):
            pot, rate, rb = a * cap_st * 0.75 * COMMERCIAL_RATE, COMMERCIAL_RATE, "tax per sq ft of commercial floor space (housing not permitted)"
        else:
            pot, rate, rb = stories_potential(x, a, cap_st, senior=bool(rule.get("senior_only")), a_site=a_tab if k == "stories_by_lot" else None)
        util = cur / cap_st if cur is not None else (x["billed"] / pot if pot else 1)
    elif k in ("far", "far_by_lot"):
        a_tab, n_asm = jsq_lot_area(x, dist, a) if k == "far_by_lot" else (a, 0)
        far = rule["far"] if k == "far" else lookup(rule["table"], a_tab)
        asm_note = (f"; FAR for the {a_tab:,.0f} sq ft that could be assembled with {n_asm} older lot(s) on this block"
                    if n_asm and k == "far_by_lot" and lookup(rule["table"], a_tab) > lookup(rule["table"], a) else "")
        if rule.get("no_housing"):
            pot, rate, rb = a * far * COMMERCIAL_RATE, COMMERCIAL_RATE, "tax per sq ft of commercial floor space (housing not permitted)"
        else:
            pot, rate, rb = far_potential(x, a, far, a_site=a_tab if k == "far_by_lot" else None)
        if rule.get("hpa_cap") and "apartment" in rb:
            cap_units = a / 43560 * rule["hpa_cap"]
            if pot / rate > cap_units:
                pot = cap_units * rate
                rb += f"; capped at {rule['hpa_cap']} homes/acre"
        cap_st = far  # reported as FAR
        # utilization: current floor area vs allowed (bldg_sqft if known, else stories x 75% coverage,
        # else the current bill as a share of the potential)
        if rec["vacant"]:
            util = 0.0
        elif x.get("bldg_sqft") or x.get("units") or cur is not None:
            # floor area: recorded floor area or ~1,000 gross sq ft per home (larger of the two guards bad data);
            # stories x 75% coverage only when neither is known (it overstates low-rise garden complexes on big lots)
            est = (cur or 0) * 0.75 * a
            bs = x.get("bldg_sqft") or 0
            if bs and not x.get("units") and bs < 0.2 * est:
                bs = 0                                   # implausibly small recorded floor area (bad data)
            known = max(bs, (x.get("units") or 0) * 1250)  # ~1,250 gross sq ft per home incl. corridors
            fa = known if known else est
            util = fa / (far * a)
        else:
            util = x["billed"] / pot if pot else 1
    elif k == "homes_per_acre":
        rate, rb = unit_rate(x)
        homes = a / 43560 * rule["hpa"]
        if PEERS.applies(x) and (homes * GSF_PER_UNIT >= TOWER_MIN_SF or x.get("hood") in _PH):
            # tower-scale, or Newport at any size (its plan density means mid/high-rise even on small lots): nearby towers
            rate, rb = tower_rate(x); rb = f"tax per tower apartment ({rb})"
        pot = homes * rate
        util = 0.0 if rec["vacant"] else ((x.get("units") or 0) / homes if homes else 1)
        if cur is None and not rec["vacant"]:
            util = x["billed"] / pot if pot else 1
        if not rec["vacant"] and not x.get("units"):  # non-residential building: compare taxes
            util = x["billed"] / pot if pot else 1
    else:
        raise ValueError(k)

    # bonus scenario (same formula family, bonus parameters)
    pot_b = pot
    b = rule.get("bonus")
    if b:
        if b["kind"] in ("stories", "stories_by_lot"):
            st_b = b["stories"] if b["kind"] == "stories" else lookup(b["table"], a)
            if st_b:
                pot_b = max(pot, stories_potential(x, a, st_b, senior=bool(rule.get("senior_only")))[0])
        elif b["kind"] in ("far", "far_by_lot"):
            far_b = b["far"] if b["kind"] == "far" else lookup(b["table"], a)
            if far_b:
                pot_b = max(pot, far_potential(x, a, far_b)[0])
        elif b["kind"] == "homes_per_acre":
            ur, _ = unit_rate(x)
            if PEERS.applies(x) and (a / 43560 * b["hpa"] * GSF_PER_UNIT >= TOWER_MIN_SF or x.get("hood") in _PH):
                ur = tower_rate(x)[0]
            pot_b = max(pot, a / 43560 * b["hpa"] * ur)

    # Journal Square corner bonuses (bonus scenario)
    ck = f'{x["block"]}-{x["lot"]}'
    if p == "Journal Square 2060" and ck in CORNER and k in ("stories", "stories_by_lot"):
        cs = corner_stories(dist, a, CORNER[ck])
        base_st = cap_st or 0
        if "E" in CORNER[ck]:
            cs = (cs or base_st) + 2
        if cs and cs > base_st:
            pot_b = max(pot_b, stories_potential(x, a, cs)[0])
            b = {"note": f"corner bonus {'/'.join(sorted(set(CORNER[ck])))} to {cs} stories (Map 3)"}

    # Journal Square street-extension bonuses (bonus scenario): lots in Block 8101 next to the Central Avenue Extension,
    # and lots in Blocks 7902-7904 along the Homestead Place Extension, may build under Zone 3 rules (Table 8) if
    # they build the street / walkway. This is how 15 Central Ave, 9 Homestead Pl, 26 Van Reipen and 28 Cottage
    # reached 20-27 stories in Zone 4. Uses the block's assemblable area, like the base tables.
    if p == "Journal Square 2060" and dist.startswith("Zone 4 -") and x["block"] in ("8101", "7902", "7903", "7904"):
        z3 = rules.get("Zone 3 - Commercial Center")
        st3 = lookup(z3["table"], jsq_lot_area(x, dist, a)[0]) if z3 else None   # Zone 3 height for the assemblable area
        if st3 and st3 > (cap_st or 0):
            pb3 = stories_potential(x, a, st3)[0]
            if pb3 > pot_b:
                pot_b = pb3
                b = {"note": ("Central Avenue" if x["block"] == "8101" else "Homestead Place") +
                             f" Extension bonus: Zone 3 heights ({st3} stories) for building the street extension"}

    rt = rate_of(x)
    abated = bool(rt and (x.get("yr_built") or 0) >= 1995 and rt < abated_cut)
    if desc.upper().startswith(("PROP", "PR.")) and not _not_started(x["block"], x["lot"], desc):
        cat = "built out / recent"   # approved and under way
    elif desc.upper().startswith(("PROP", "PR.")):
        cat = "vacant / parking"     # approved but not started
    elif rec["vacant"]:
        cat = "vacant / parking"
    elif k == "capacity" and not x.get("stories") and not desc.strip():
        cat = "vacant / parking"            # no building record at all
    elif k == "capacity" and not x.get("stories"):
        cat = "underbuilt"                  # a building without a story count (e.g. industrial) in a capacity plan
    elif util is not None and util <= 0.5 and not (abated and ((x.get("units") or 0) >= 5 or (x.get("stories") or 0) >= 4)) and (
            (x.get("yr_built") or 0) < 2000 or (util <= 0.3 and (x.get("stories") or 0) <= 2 and (x.get("units") or 0) < 5
             and (x.get("yr_built") or 0) < 2016 and not re.search(r"CHURCH|SCHOOL|TEMPLE|MOSQUE", (x.get("bldg_desc") or "") + (x.get("owner") or ""), re.I))):
        cat = "underbuilt"
    elif k == "capacity" and (x.get("yr_built") or 0) < 2000:
        cat = "underbuilt"
    else:
        cat = "built out / recent"
    gap = round(max(0.0, pot - x["billed"]))
    rec.update({
        "cap_stories": cap_st if k not in ("far", "far_by_lot") else None,
        "cap_stories_hist": cap_st if k not in ("far", "far_by_lot") else None,
        "cap_far": cap_st if k in ("far", "far_by_lot") else None,
        "cap_basis": "From the plan: " + basis + asm_note, "rate": round(rate, 3) if rate else None, "rate_basis": rb,
        "homes_est": round(homes, 1) if k == "capacity" else None,
        "potential": round(pot), "potential_hist": round(pot), "gap": gap, "gap_hist": gap,
        "util": round(util, 3) if util is not None else None, "category": cat, "abated_likely": abated,
        "plan_highrise": bool((k in ("stories", "stories_by_lot") and cap_st and cap_st >= 10)
                              or (k in ("far", "far_by_lot") and cap_st and cap_st >= 7)
                              or (k == "homes_per_acre" and rule.get("hpa", 0) >= 150)
                              or k in ("capacity", "fixed_homes")),
        "potential_bonus": round(pot_b), "gap_bonus": round(max(0.0, pot_b - x["billed"])),
        "bonus_note": (b or {}).get("note"),
        "no_housing": bool(rule.get("no_housing")), "senior_only": bool(rule.get("senior_only")),
    })
    # historic districts: no lots in these plans are in historic districts, but keep the guard
    if x["historic"]:
        rec["cap_basis"] += "; inside a historic district"
    out.append(rec)
    report[p][cat] += 1
    if cat != "built out / recent" and not rec["public_owner"] and not rec["exempt_now"]:
        gap_by[p] += gap

# large lots: story-based estimates assume the building covers the whole lot (the story rate comes from
# mostly small, fully built lots). From 1 acre, apply 65% building coverage; from 2 acres, also net out land
# for streets and open space, ramping linearly to 60% buildable at 5 acres (the rezoning view's netting).
def land_net(area):
    ac = area / 43560
    return 1.0 if ac <= 2 else (0.6 if ac >= 5 else 1.0 - 0.4 * (ac - 2) / 3)
n_large = collections.Counter()
for m in out:
    if m["area_sqft"] < 43560:
        continue
    rb = m.get("rate_basis") or ""
    if m.get("cap_far") is not None:
        # floor-area ratios on big parcels: net out streets/open space too, unless the plan states a gross FAR
        if "gross" in (m.get("cap_basis") or "").lower():
            continue
        f = land_net(m["area_sqft"]); why = None
    elif rb in ("neighborhood", "ward", "city") or (rb.startswith("tax per tower apartment (nearby")
                                                     and "homes per acre" in (m.get("cap_basis") or "")):
        # lot x stories x story rate; homes-per-acre lots keep the same treatment when valued at the peer-tower rate
        f = 0.65 * land_net(m["area_sqft"]); why = "65% building coverage"
    elif "apartment" in rb and "stories x 65% coverage" in rb or rb == "plan land rate":
        f = land_net(m["area_sqft"]); why = None          # coverage already in the estimate
    else:
        continue
    if f >= 0.999:
        continue
    for key in ("potential", "potential_hist", "potential_bonus"):
        if m.get(key) is not None:
            m[key] = round(max(m["billed"], m[key] * f)) if m[key] > m["billed"] else m[key]
    m["gap"] = round(max(0, m["potential"] - m["billed"])); m["gap_hist"] = round(max(0, m["potential_hist"] - m["billed"]))
    if m.get("potential_bonus") is not None:
        m["gap_bonus"] = round(max(0, m["potential_bonus"] - m["billed"]))
    parts = [p for p in (why, f"{100 * land_net(m['area_sqft']):.0f}% of land buildable" if land_net(m["area_sqft"]) < 1 else None) if p]
    m["cap_basis"] = (m.get("cap_basis") or "") + "; large lot: " + ", ".join(parts)
    n_large["lots"] += 1
print("large-lot coverage/netting applied:", dict(n_large))

# base-zone density limits (LDO bulk standards, interim user document with 2022-23 amendments):
# potential can't exceed allowed homes x tax per new home (ward median; buildings of 2-19 homes vs 20+, built 2010+)
def r3_table_dpa(area):
    if area < 6000:
        return None
    return min(145, 60 + 5 * int((area - 6000) // 1000) + (5 if area >= 7500 and area < 8000 else 0)) if area < 8000 else min(145, 75 + 5 * int((area - 8000) // 1000))
def allowed_homes(zone, area):
    ac = area / 43560
    if zone in ("RH-2", "R-1"):
        return max(2, round(ac * 42))
    if zone == "R-2":
        return max(2, round(ac * 55))
    if zone == "R-3":
        return 4 if area < 6000 else round(ac * r3_table_dpa(area))
    if zone == "R-4":
        if area >= 60000:
            return round(ac * 150)
        return 4 if area < 6000 else round(ac * r3_table_dpa(area))
    if zone == "RC-1":
        return max(2, round(ac * 65))
    if zone == "RC-2":
        return max(2, round(ac * 75))
    if zone == "RC-3":
        return max(2, round(ac * 80))
    if zone == "H":
        return max(1, int(ac * 75))   # 345-58G.11: 75 homes per acre (townhouses); rounded down, never above the code
    return None   # RH-1 and NC zones: no density limit in the bulk standards
home_s, home_l = collections.defaultdict(list), collections.defaultdict(list)
for x in lots:
    u_ = x.get("units") or 0
    if (x.get("yr_built") or 0) < 2010 or u_ < 2 or x["billed"] <= 0 or is_pilot(x):
        continue
    rt_ = rate_of(x)
    if rt_ is not None and rt_ < abated_cut:
        continue
    (home_s if u_ < 20 else home_l)[str(x.get("ward"))].append(x["billed"] / u_)
    (home_s if u_ < 20 else home_l)["all"].append(x["billed"] / u_)
home_s = {k: st.median(v) for k, v in home_s.items() if len(v) >= 10}
home_l = {k: st.median(v) for k, v in home_l.items() if len(v) >= 10}
n_den = collections.Counter()
for m in out:
    if m["redev"] or (m.get("rate_basis") or "") not in ("neighborhood", "ward", "city"):
        continue
    _z = "NC-3" if (m["zone"] == "H" and str(m["block"]) in ("14301", "14302")) else m["zone"]   # Paulus Hook north of York: NC-3
    h = allowed_homes(_z, m["area_sqft"])
    if not h:
        continue
    tbl = home_s if h < 20 else home_l
    ut = tbl.get(str(m.get("ward"))) or tbl["all"]
    cap_d = h * ut
    hit = False
    for key in ("potential", "potential_hist", "potential_bonus"):
        if m.get(key) is not None and m[key] > cap_d and m[key] > m["billed"]:
            m[key] = round(max(cap_d, m["billed"])); hit = True
    if hit:
        m["gap"] = round(max(0, m["potential"] - m["billed"])); m["gap_hist"] = round(max(0, m["potential_hist"] - m["billed"]))
        if m.get("potential_bonus") is not None:
            m["gap_bonus"] = round(max(0, m["potential_bonus"] - m["billed"]))
        m["cap_basis"] = (m.get("cap_basis") or "") + f"; density limit: {h} homes x ${ut:,.0f} per new home"
        n_den[m["zone"]] += 1
print("density limits binding:", dict(n_den), "| per-home tax small", {k: round(v) for k, v in home_s.items()}, "large", {k: round(v) for k, v in home_l.items()})

# PILOT projects: built (or listed with an agreement in force) -> built out; the lot's bill understates what it pays
lot_by = {(x["block"], x["lot"]): x for x in lots}
n_pilot = collections.Counter()
for m in out:
    x_ = lot_by.get((m["block"], m["lot"]))
    if not x_ or not is_pilot(x_):
        continue
    v_ = PILOT[(m["block"], m["lot"])]
    m["pilot"] = v_["name"]
    if pilot_built(x_) and m["category"] != "built out / recent":
        n_pilot[m["category"]] += 1
        n_pilot["$"] += m["gap_hist"] if not m["public_owner"] and not m["exempt_now"] else 0
        m["category"] = "built out / recent"
        m["cap_basis"] = (m.get("cap_basis") or "") + f"; PILOT project ({v_['name']}, {v_['type']}) - treated as built"
print("PILOT lots reclassified as built:", dict(n_pilot))
# recently built / regulated affordable housing is not a redevelopment candidate (affordable.py)
from affordable import affordable
n_aff = collections.Counter()
for m in out:
    x_ = lot_by.get((m["block"], m["lot"]))
    why = affordable(x_) if x_ else None
    if not why:
        continue
    m["affordable"] = why
    if m["category"] != "built out / recent":
        n_aff[m["category"]] += 1
        n_aff["$ private"] += m["gap_hist"] if not m["public_owner"] and not m["exempt_now"] else 0
        m["category"] = "built out / recent"
        m["cap_basis"] = (m.get("cap_basis") or "") + f"; affordable housing ({why}) - not a redevelopment candidate"
print("affordable housing lots reclassified as built:", dict(n_aff))

# ---- district-wide (plan-wide) capacity pools (user feedback: capacity is allocated plan-wide, not per parcel,
# and unused commercial zoning has no demand). Remaining homes = district cap - homes already built in the district;
# candidate lots share what's left in proportion to what each could hold on its own. New commercial space is valued at 0.
CONDO_TAX_PER_UNIT = 20000      # condo buildings bill through one common-area lot: units ~ bill / $20K (waterfront condos)
def existing_units(x):
    u_ = x.get("units") or 0
    if u_: return u_
    mm = re.search(r"(\d{2,4})\s*U\b", (x.get("bldg_desc") or "").upper())
    if mm: return int(mm.group(1))
    if (x.get("bldg_desc") or "").upper() == "COMMON AREA" and x["billed"] > 0: return x["billed"] / CONDO_TAX_PER_UNIT
    return 0
def existing_floor(x):
    return max(x.get("bldg_sqft") or 0, (x.get("stories") or 0) * 0.75 * x["area_sqft"], existing_units(x) * 1000)
def district_lots(plan, dists, block=None):
    zn = GIS_NAME.get(plan, plan)
    out_ = []
    for x in lots:
        if x["zone"] != zn: continue
        if block and x["block"] != block: continue
        if dists and district_of(plan, x["lon"], x["lat"]) not in dists: continue
        out_.append(x)
    return out_
POOLS = [  # plan, districts, block, kind, value, note
    ("Newport", ["Residential Northern", "Residential Southern"], None, "hpa", 200 * 0.9,
     "Residential District: 200 homes/acre overall across the district, with 10% kept as open space"),
    ("Newport", ["Community Commercial"], None, "hpa", 152,
     "Community Commercial: housing alongside other uses (taken as half of FAR 7 = 152 homes/acre district-wide)"),
    ("Newport", ["Office Commercial"], None, "match_commercial", None,
     "Office Commercial: housing may not exceed the commercial floor area built; no new office demand assumed"),
    ("Newport", ["Waterfront Commercial"], None, "hpa", 87,
     "Waterfront Commercial: housing up to half of FAR 4 (87 homes/acre) district-wide"),
    ("Harsimus Cove Station", ["West Neighborhood Dist"], None, "total", 5713,
     "West Neighborhood District: 5,713 homes in total across its development blocks"),
    ("Harsimus Cove Station", ["East Waterfront Dist"], None, "hpa", 300,
     "East Waterfront District: 300 homes/acre, tracked district-wide through density transfers"),
    ("Colgate", ["Mixed Use"], None, "far_total", 12, "Mixed Use District: average FAR 12 across the district"),
    ("Colgate", ["Esplanade District"], None, "far_total", 7, "Esplanade District: average FAR 7 (and 300 homes/acre) across the district"),
    ("Moris Canal", None, "17503", "total", 180, "Block 17503: no more than 180 homes in total"),
    ("Moris Canal", ["Berry Lane Park Overlay South"], None, "total", 170, "Berry Lane Park Overlay: no more than 170 homes"),
]
pool_report = []
for plan, dists, block, kind, val, note in POOLS:
    L_ = district_lots(plan, dists, block)
    if not L_: continue
    acres = sum(x["area_sqft"] for x in L_) / 43560
    have = sum(existing_units(x) for x in L_)
    if kind == "hpa":
        cap = val * acres
    elif kind == "total":
        cap = val
    elif kind == "far_total":
        cap = (val * acres * 43560 - sum(existing_floor(x) for x in L_)) / GSF_PER_UNIT + have
    elif kind == "match_commercial":
        com = sum(existing_floor(x) for x in L_ if not existing_units(x) and (x.get("stories") or 0) >= 3)
        cap = com / GSF_PER_UNIT
    remaining = max(0.0, cap - have)
    zn = GIS_NAME.get(plan, plan)
    keys_ = {(x["block"], x["lot"]) for x in L_}
    cands = [m for m in out if (m["block"], m["lot"]) in keys_ and m["category"] != "built out / recent"
             and not m.get("no_housing") and (m.get("potential_hist") or 0) > 0]
    def per_home(m):   # tax per home the lot's estimate implies (story-valued lots: ward rate for new 20+ home buildings)
        return m["rate"] if (m.get("rate") or 0) > 100 else (big_m.get("w:" + str(m.get("ward"))) or tower_city)
    implied = sum(m["potential_hist"] / per_home(m) for m in cands)
    f = min(1.0, remaining / implied) if implied else 1.0
    for m in cands:
        if f < 0.999:
            for key in ("potential", "potential_hist", "potential_bonus"):
                if m.get(key) is not None:
                    m[key] = round(max(m["billed"], m[key] * f))
            m["gap"] = round(max(0, m["potential"] - m["billed"])); m["gap_hist"] = round(max(0, m["potential_hist"] - m["billed"]))
            m["gap_bonus"] = round(max(0, (m.get("potential_bonus") or m["potential_hist"]) - m["billed"]))
        m["cap_basis"] = (m.get("cap_basis") or "") + (f"; {note}: about {cap:,.0f} homes allowed, {have:,.0f} already built, "
                                                        f"{remaining:,.0f} left" + (f" (shared: this lot's estimate x{f:.2f})" if f < 0.999 else ""))
    pool_report.append((plan, dists or block, round(acres, 1), round(cap), round(have), round(remaining), round(implied), round(f, 2)))
for r_ in pool_report: print("pool", r_)
# commercial-only districts: no demand for new commercial space -> no gap
n_com = 0
for m in out:
    if m.get("no_housing") and m["category"] != "built out / recent":
        for key in ("potential", "potential_hist", "potential_bonus"):
            m[key] = round(m["billed"])
        m["gap"] = m["gap_hist"] = m["gap_bonus"] = 0
        m["cap_basis"] = (m.get("cap_basis") or "") + "; commercial-only district: no demand for new commercial space assumed"
        n_com += 1
print("commercial-only lots zeroed:", n_com)

# plan-wide home caps for floor-area plans: scale candidate lots so implied new homes fit remaining capacity
HOME_CAPS = {"Liberty Harbor North": 8536 + 6682}
for p_, cap_ in HOME_CAPS.items():
    zn = GIS_NAME.get(p_, p_)
    L = [x for x in lots if x["zone"] == zn]
    tr = tower_city
    existing = sum((x.get("units") or 0) for x in L) + sum(
        x["billed"] / tr for x in L if is_condo(x) and not x.get("units"))
    cand = [m for m in out if m["zone"] == zn and m["category"] != "built out / recent"
            and "apartment" in (m.get("rate_basis") or "")]
    implied = sum(m["potential"] / m["rate"] for m in cand)
    remaining = max(0.0, cap_ - existing)
    f = min(1.0, remaining / implied) if implied else 1.0
    for m in cand:
        for key in ("potential", "potential_hist", "potential_bonus"):
            if m.get(key) is not None:
                m[key] = round(m[key] * f)
        m["gap"] = m["gap_hist"] = round(max(0, m["potential"] - m["billed"]))
        m["gap_bonus"] = round(max(0, (m.get("potential_bonus") or m["potential"]) - m["billed"]))
        m["cap_basis"] += f"; scaled x{f:.2f} so new homes fit the plan's {cap_:,}-home total ({existing:,.0f} existing)"
    print(f"{p_}: cap {cap_:,}, existing ~{existing:,.0f}, implied new {implied:,.0f}, scale {f:.2f}")
# affordable set-asides: deed-restricted units assessed lower (affordable ~50% of market tax, workforce ~80%)
AFFORDABLE = {  # plan zone -> (multiplier on new potential, note, applies_to_bonus_only)
    # JSQ 2060: set-aside (10% in low/moderate/middle-income tracts, 15% upper) applies only in Zones 1-3 and 9, and in
    # Zones 1 and 3 it comes with 5,000 sq ft of extra floor area per affordable unit (+250 amenity), which more than
    # replaces the affordable units' space -> no discount on base potential. Zones 4-8 and 10-12 are exempt.
    "Bayfront I": (1 - 0.20 * 0.5 - 0.15 * 0.2, "35% income-restricted (20% affordable at ~50%, 15% workforce at ~80% of market tax)", False),
    "Liberty Harbor North": (1 - 0.15 * 0.5, "15% affordable set-aside at ~50% of market tax", False),
    "Canal Crossing": (1 - 0.09 * 0.5, "9% affordable set-aside at ~50% of market tax", False),
    "Laurel Saddlewood": (1 - 0.05 * 0.2, "5% workforce units (up to 120% AMI) at ~80% of market tax", False),
    "Jersey Avenue Light Rail": (1 - 0.10 * 0.5, "10% affordable for bonus projects at ~50% of market tax", True),
}
for m in out:
    a_ = AFFORDABLE.get(m["zone"])
    if not a_ or m["category"] == "built out / recent":
        continue
    f_, note_, bonus_only = a_
    if m["zone"] == "Journal Square 2060" and m.get("rate") and "apartment" not in (m.get("rate_basis") or "") and m["potential"] < 30 * 8600:
        continue  # set-aside applies to developments of 30+ homes
    keys = ("potential_bonus",) if bonus_only else ("potential", "potential_hist", "potential_bonus")
    for key in keys:
        if m.get(key) is not None:
            m[key] = round(m[key] * f_)
    if not bonus_only:
        m["gap"] = round(max(0, m["potential"] - m["billed"])); m["gap_hist"] = round(max(0, m["potential_hist"] - m["billed"]))
    if m.get("potential_bonus") is not None:
        m["gap_bonus"] = round(max(0, m["potential_bonus"] - m["billed"]))
    m["cap_basis"] = (m.get("cap_basis") or "") + f"; {note_}"
for m in out:
    m.setdefault("potential_bonus", m.get("potential_hist"))
    m.setdefault("gap_bonus", m.get("gap_hist"))
# ---- known PILOT deals (user: don't contradict known data)
# Canal Crossing: Council approved two 30-year PILOTs (Sept 2026) for 880-900 Garfield Ave: 508 homes, 102 affordable (~20%),
#   projected stabilized PILOT $1.95M/yr ($1.85M, 95%, to the city; 30-year city total $87.8M) -> ~$3,840 per home. Other Canal Crossing phases: same per-home PILOT.
# Bayfront I: 30-year PILOT approved for its first building (Sept 2023); 35% affordable at 50-60% AMI. All phases assumed PILOT,
#   per home scaled from Canal Crossing for the deeper set-aside: 3,840 x (0.65 + 0.35 x 0.4) / (0.80 + 0.20 x 0.4) ~ $3,450.
CANAL_PER_HOME = 1_950_000 / 508
BAY_PER_HOME = CANAL_PER_HOME * (0.65 + 0.35 * 0.4) / (0.80 + 0.20 * 0.4)
# Phase 1A = 850-870 Garfield, 1B = 874-902 Garfield (user): tax lots 21501-18.01 (880), 19.01 (884) and 20.01 (900)
CANAL_APPROVED = {("21501", "20.01"), ("21501", "18.01"), ("21501", "19.01")}
appr = [m for m in out if (m["block"], m["lot"]) in CANAL_APPROVED]
appr_area = sum(m["area_sqft"] for m in appr) or 1
for m in out:
    z = m["zone"]
    if z not in ("Canal Crossing", "Bayfront I") or m.get("homes_est") is None:
        continue
    ph = CANAL_PER_HOME if z == "Canal Crossing" else BAY_PER_HOME
    if (m["block"], m["lot"]) in CANAL_APPROVED:
        share = m["area_sqft"] / appr_area
        extra = max(0.0, m["homes_est"] - 508 * share)
        pot = 1_950_000 * share + extra * ph
        note = (f"Phase 1 (1A: 850-870, 1B: 874-902 Garfield): 508 homes (102 affordable), two 30-year PILOTs (Sept 2026), stabilized PILOT $1.95M/yr ($1.85M to the city), this lot's share "
                f"${1_950_000 * share / 1e6:.2f}M" + (f"; plus {extra:,.0f} more plan homes at ${ph:,.0f} PILOT each" if extra >= 1 else ""))
    else:
        pot = m["homes_est"] * ph
        note = (f"PILOT assumed at ${ph:,.0f} per home (Canal Crossing's approved 880-900 Garfield deal" +
                ("" if z == "Canal Crossing" else ", scaled for Bayfront's 35% affordable at 50-60% AMI; Bayfront's first building has a 30-year PILOT") + ")")
    for key in ("potential", "potential_hist", "potential_bonus"):
        m[key] = round(pot)
    m["gap"] = m["gap_hist"] = m["gap_bonus"] = round(max(0, pot - m["billed"]))
    m["cap_basis"] = re.sub(r"; \d+% affordable set-aside[^;]*|; 35% income-restricted[^;]*", "", m.get("cap_basis") or "") + "; " + note
    m["pilot_assumed"] = True
    m["rate"], m["rate_basis"] = round(ph), "PILOT per home (known deal)"
# NJ Transit lots shown with private sites: a sale would come with a PILOT (same comparable, ~57% of regular taxes)
_fpj = json.load(open("featured_public.json"))
_njt = {tuple(k.split("-", 1)) for g, v in _fpj.items() if "NJ Transit" in g for k in v}
PUBLIC_PILOT_RATIO = round(CANAL_PER_HOME / (7105 * (1 - 0.09 * 0.5)), 2)
for m in out:
    if (m["block"], m["lot"]) in _njt and not m.get("pilot_assumed"):
        for key in ("potential", "potential_hist", "potential_bonus"):
            if m.get(key) is not None:
                m[key] = round(m[key] * PUBLIC_PILOT_RATIO)
        m["gap"] = round(max(0, m["potential"] - m["billed"])); m["gap_hist"] = round(max(0, m["potential_hist"] - m["billed"]))
        m["gap_bonus"] = round(max(0, (m.get("potential_bonus") or m["potential_hist"]) - m["billed"]))
        m["cap_basis"] = (m.get("cap_basis") or "") + f"; NJ Transit land: PILOT assumed at ~{PUBLIC_PILOT_RATIO:.0%} of regular taxes"
        m["pilot_assumed"] = True
# Newport Pier Park pier (15 Park Lane South, Block 7302 Lot 5; user feedback): most of the pier's edge was approved in
# 2022 as a public park (P20-115) with the interior left vacant. Modeled as about 100 homes on the interior at the
# nearby-tower rate. The small count already reflects how hard the pier is to build on, so no separate pier discount,
# and no rezoning upside.
LOT_HOMES = {("7302", "5"): (100, "Newport Pier Park (P20-115, 2022): edge approved as a public park; about 100 homes "
                                  "assumed on the interior")}
for m in out:
    lh = LOT_HOMES.get((m["block"], m["lot"]))
    if not lh:
        continue
    tr, tb = tower_rate(m)
    m["potential"] = m["potential_hist"] = m["potential_bonus"] = round(lh[0] * tr)
    m["gap"] = m["gap_hist"] = m["gap_bonus"] = round(max(0, m["potential"] - m["billed"]))
    m["rate"], m["rate_basis"] = round(tr), f"tax per tower apartment ({tb})"
    m["cap_basis"] = f"From the plan: {lh[1]}, at ${tr:,.0f} per home ({tb})"
    m["homes_est"] = lh[0]; m["no_water_discount"] = True; m["no_rezoning"] = True
# ---- Planning Board approvals (user's 2021-2026 agendas, Oct 2026 audit) -------------------------------------------
# Projects with 10+ homes that the board approved (action agendas), extended or amended (so approved earlier), or heard
# with no further carry (outcome not in the files, likely approved), whose lots aren't built or under construction.
# An approval is at least what the lot can hold: the lot is valued at the approved homes when that is more than the
# zoning estimate, including lots the zoning screens had left out (approval by variance or plan amendment).
# Groups with any lot already built or under way are skipped (the approval is being, or has been, used).
import os as _os2
_PB = json.load(open("pb_approvals.json")) if _os2.path.exists("pb_approvals.json") else []
# Zoning Board approvals found by lot checks (the Planning Board files don't cover that board). 2 Hoboken Ave (6001-46,
# R-3, JDA): 13 stories, 192 homes, retail and a garage; final site plan approved July 2018, amended July 2020, and a 2022
# administrative amendment (Z22-008, height 145 to 150 ft); the tax roll lists the proposed building, land only; the
# entitled site is being marketed for sale or joint venture, so not started.
_PB = _PB + [{"keys": ["6001-46"], "units": 192, "stories": 13, "board": "Zoning Board",
              "status": "final site plan approved Jul 2018, amended Jul 2020 and 2022 (Z22-008); not started",
              "cases": ["Zoning Board 2018", "Z22-008"], "addr": "2 Hoboken Ave", "last": "2022", "built": False}]
_MOD = json.load(open("core/data/modiv_lots.json"))["lots"] if _os2.path.exists("core/data/modiv_lots.json") else {}
_LHC = json.load(open("core/out/lot_homes.json")) if _os2.path.exists("core/out/lot_homes.json") else {}
_LB = {(x["block"], x["lot"]): x for x in lots}
_OUT = {(m["block"], m["lot"]): m for m in out}
_pb_n = collections.Counter(); _PB_RES = {}
for g in _PB:
    _gid = "; ".join(g["cases"])
    if g.get("homes_under_way"):   # a phase already being built isn't untapped: value only the rest (590 Grand St, Dec 22, 2026)
        g = dict(g, units=g["units"] - g["homes_under_way"], status=g["status"] + f"; {g['homes_under_way']} more homes under construction are left out")
    if g.get("pending"):   # no board decision yet: the zoning estimate stands
        _pb_n["pending, no decision (skipped)"] += 1; _PB_RES[_gid] = "pending: no board decision yet"; continue
    if g.get("built"):
        _pb_n["built (skipped)"] += 1; _PB_RES[_gid] = "built (tax roll)"; continue
    ks = [tuple(k.split("-", 1)) for k in g["keys"]]
    xs = []
    for k in ks:   # renumbered lots: fall back to the mapped parent lot (e.g. 11606-1.01 -> 11606-1)
        kk = k if k in _LB else (k[0], k[1].split(".")[0])
        if kk in _LB and _LB[kk] not in xs: xs.append(_LB[kk])
    if not xs:
        _pb_n["no lot on the map"] += 1; _PB_RES[_gid] = "no lot on the map"; continue
    under_way = False
    for x in xs:
        md = _MOD.get(f'{x["block"]}-{x["lot"]}') or [0, 0]
        d_ = (x.get("bldg_desc") or "").upper()
        if d_.startswith("FOUNDATION") or (re.match(r"(PROP|PR\.)", d_) and (md[1] or 0) >= 500000) \
                or ((x.get("yr_built") or 0) >= 2016 and (x.get("stories") or 0) >= 5) \
                or ((md[1] or 0) >= 5_000_000 and re.match(r"\d+\s*\(?\d*\)?S", d_) and not re.match(r"[1-4]S", d_)):
            under_way = True   # a 5+ story building carrying $5M+ of building value is already there (e.g. Aviva, 626 Summit)
    # Nov 5 2026: the record-by-record home count (core/lot_homes.py) shows the approval already built when the lots hold
    # at least 80% of the approved homes (e.g. P20-143, The Journal at 2-38 Journal Sq, whose lot code is only "COMMON AREA")
    if g["units"] and sum((_LHC.get(f'{x["block"]}-{x["lot"]}') or {}).get("existing", 0) for x in xs) >= 0.8 * g["units"]:
        _pb_n["built (home count)"] += 1; _PB_RES[_gid] = "built (record-by-record home count)"; continue
    # Dec 22, 2026 (user): the old test skipped any approval above 1,500 homes an acre. It threw out real towers (Homestead
    # Market, 8-16 Lott St), hid wrong lots and let small misfits through, so it's gone. An approval that can't fit its
    # matched lots (650 sq ft a home filling every floor) is now valued as usual and printed for a lot check.
    _sf = sum(x["area_sqft"] for x in xs)
    if g.get("stories") and _sf and g["units"] * 650 > g["stories"] * _sf:
        print(f"  CHECK LOTS: {g.get('addr')} ({_gid}): {g['units']} homes on {g['stories']} floors don't fit {_sf:,.0f} sq ft ({', '.join(g['keys'])})")
    if all((x["block"], x["lot"]) in CANAL_APPROVED for x in xs):   # Canal Crossing Phase 1 (Dec 22, 2026): its actual PILOT stands
        _pb_n["known PILOT deal kept"] += 1; _PB_RES[_gid] = "valued at its known PILOT"; continue
    _PB_RES[_gid] = "zoning estimate already higher"
    if under_way:
        _pb_n["built / under way (skipped)"] += 1; _PB_RES[_gid] = "built or under way"; continue
    tot_a = sum(x["area_sqft"] for x in xs) or 1
    for x in xs:
        k = (x["block"], x["lot"]); sh = x["area_sqft"] / tot_a
        rt, rb = tower_rate(x) if ((g.get("stories") or 0) >= 10 or g["units"] >= 100) else (unit_rate(x) if g["units"] >= 20 else small_rate(x))
        if g["units"] < 20: rb = f"tax per home in new 2-19 home buildings, {rb}"
        pot = g["units"] * sh * rt
        m = _OUT.get(k)
        if m is None:
            plan = plan_zone.get(x["zone"]) or x["zone"]
            m = rec_of(x, plan, None)
            _tmpl = out[0] if out else {}
            for _kk in _tmpl:
                m.setdefault(_kk, None)
            m.update({"category": "built out / recent", "potential": 0, "potential_hist": 0, "potential_bonus": 0,
                      "gap": 0, "gap_hist": 0, "gap_bonus": 0, "cap_basis": "", "cap_stories": g.get("stories"),
                      "cap_stories_hist": g.get("stories"), "cap_far": None})
            out.append(m); _OUT[k] = m; _pb_n["lot added"] += 1
        # A small site (under 20,000 sq ft in all) builds the one approved building, so the approval sets its value
        # both ways (user, Oct 2026: 26 Bright St). Larger sites keep the approval as a floor only, since zoning may
        # allow more than an approved phase.
        small_ = tot_a < 20000
        higher_ = pot <= max(m.get("potential") or 0, m.get("potential_hist") or 0) and m.get("category") != "built out / recent"
        if higher_ and not small_:
            _pb_n["zoning estimate already higher"] += 1; continue
        if higher_: _pb_n["small site: approval below zoning estimate, approval used"] += 1
        m["potential"] = m["potential_hist"] = round(pot if small_ else max(pot, m.get("potential") or 0))
        m["potential_bonus"] = round(pot if small_ else max(pot, m.get("potential_bonus") or 0))
        m["gap"] = m["gap_hist"] = round(max(0, m["potential"] - m["billed"]))
        m["gap_bonus"] = round(max(0, m["potential_bonus"] - m["billed"]))
        m["category"] = "vacant / parking" if is_vac(x) or not (x.get("stories") or x.get("units")) else "underbuilt"
        m["homes_est"] = round(g["units"] * sh, 1); m["realization"] = 1.0; m["approved"] = True
        m["rate"], m["rate_basis"] = round(rt), rb
        m["cap_basis"] = (f"{g.get('board', 'Planning Board')}: {g['units']} homes{' / ' + str(g['stories']) + ' stories' if g.get('stories') else ''} "
                          f"({', '.join(g['cases'][:3])}, {g['status']}; last on an agenda {g.get('last')}), this lot's share "
                          f"{g['units'] * sh:.0f} homes at ${rt:,.0f} each; " + (m.get("cap_basis") or ""))
        _pb_n["lots valued at the approval"] += 1; _PB_RES[_gid] = "valued at the approval"
print("planning board approvals", dict(_pb_n))
print("small-building rate", {k: round(v) for k, v in small_m.items() if k.startswith("w:") or k in ("city", "Van Vorst Park", "Paulus Hook", "Hamilton Park", "Harsimus")})
json.dump(_PB_RES, open("pb_applied.json", "w"), indent=1)
json.dump(out, open("model.json", "w"))
P["floor_rate_city"] = floor_city
P["per_unit_city"] = unit_city
P["plan_overrides"] = {p: dict(report[p]) for p in PLANS}
json.dump(P, open("model_params.json", "w"), indent=1, default=str)

print("tower $/apartment by ward", {k: round(v) for k, v in tower_m.items()}, "city", round(tower_city))
print("floor rate city $/sf", round(floor_city, 2), "| tax per new home city", round(unit_city))
old = collections.defaultdict(float)
for m in base_model:
    if m["zone"] in plan_zone and m["category"] != "built out / recent" and not m["public_owner"] and not m["exempt_now"]:
        old[plan_zone[m["zone"]]] += m["gap_hist"]
for p in PLANS:
    print(f"{p:22} before ${old[p]/1e6:6.1f}M  after ${gap_by[p]/1e6:6.1f}M  ", dict(report[p]))
priv = [m for m in out if m["category"] != "built out / recent" and not m["public_owner"] and not m["exempt_now"]]
print("Liberty Harbor North after cap, private $M", round(sum(m["gap"] for m in priv if m["zone"] == "Liberty Harbor North") / 1e6, 1))
alls = [m for m in out if m["category"] != "built out / recent"]
print("with bonuses, private taxed $M", round(sum(m["gap_bonus"] for m in priv) / 1e6))
print("city total private taxed $M", round(sum(m["gap_hist"] for m in priv) / 1e6), "| incl public", round(sum(m["gap_hist"] for m in alls) / 1e6),
      "| sites", len(priv))
