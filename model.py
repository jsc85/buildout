"""Estimate each lot's untapped property-tax potential, capped by zoning and historic districts.

potential_tax = lot_area * allowed_stories * rate
  rate = median (billed / (lot_area * stories)) among recent (built 2000+), fully taxed
         buildings in the same neighborhood (fallback: ward, then city).
gap = potential_tax - current billed (>= 0)
"""
import sys as _csys, os as _cos; _csys.path.insert(0, _cos.path.join(_cos.path.dirname(_cos.path.abspath(__file__)), "core"))   # shared core
from approved import not_started as _not_started
import json, re, statistics as st, collections, csv
import numpy as np

r = json.load(open("lots_joined.json"))

# ---------------------------------------------------------------- classification
VACANT_RE = re.compile(r"(^|[^H])VAC(ANT|\.|\s)|PARKING|PAVED (LOT|PARK)|^VAC", re.I)


def is_vacant(x):
    d = (x.get("bldg_desc") or "").upper()
    return bool(VACANT_RE.search(d)) and "HVAC" not in d


def is_condo(x):
    d = (x.get("bldg_desc") or "").upper()
    o = (x.get("owner") or "").upper()
    return d == "COMMON AREA" or "CONDO" in o


PUBLIC_RE = re.compile(
    r"CITY OF JERSEY|JERSEY CITY REDEV|J\.?C\.? REDEV|HOUSING AUTH|BOARD OF ED|BD OF ED|UNITED STATES|"
    r"STATE OF N|N\.?J\.? TRANSIT|NJ TRANSIT|PORT AUTH|COUNTY OF HUDSON|HUDSON COUNTY|TRANSIT CORP|"
    r"CONRAIL|PATH|TURNPIKE|DEPT OF TRANS|MUNICIPAL UTIL", re.I)

UTIL_OWNER = re.compile(r"TRANSMISSION|PUBLIC SERVICE ELEC|PSE ?& ?G|ELECTRIC & GAS|WATER CO|VERIZON|MUNICIPAL UTIL", re.I)
NOT_DEV_BASE = re.compile(r"ROW|STREET|MAIN STEM|2ND CLASS|SEVERAGE|SEWERAGE|SEWAGE|^PARK$|RAILROAD|R\.R\.|TUNNEL VENT|WALKWAY|LIGHT RAIL|PATH STATION|ELECTRIC SUBSTA|CEMETERY|PLAYGROUND", re.I)

# ---------------------------------------------------------------- zoning caps
# Base-zone max stories (Jersey City Ch. 345, as summarized by Zoneomics). Lot-size-dependent rules
# use lot area because lot width / corner status are not in the data.
def base_max_stories(zone, area):
    if zone in ("RH-1", "RH-2", "R-1"):
        return 3
    if zone == "R-2":
        return 4
    if zone == "R-3":
        return 8 if area >= 6000 else 4
    if zone == "R-4":
        return 11 if area >= 60000 else 8
    if zone == "RC-1":
        return 3          # 4 on corner lots; corners not identifiable -> conservative
    if zone == "RC-2":
        return 5 if area >= 5000 else 4   # >50 ft wide lots get 5; ~100 ft deep lots assumed
    if zone == "RC-3":
        return 4
    if zone == "NC-1":
        return 5
    if zone == "NC-2":
        return 6
    if zone == "NC-3":
        return 11         # 110 ft
    if zone == "H":
        return 4          # 345-58G: townhouses four stories and 40 ft (user, Dec 16, 2026; was estimated at 5 from buildings)
    return None


BASE_ASM_ZONES = ("R-3", "R-4", "RC-2")
def _base_asm_ok(x):
    return ((x.get("yr_built") or 0) < 2000 and (x.get("stories") or 0) <= 4 and (x.get("units") or 0) < 20
            and not is_condo(x) and x["area_sqft"] >= 500)
BASE_ASM = collections.defaultdict(float); BASE_ASM_N = collections.Counter()
for _x in r:
    if _x.get("zone") in BASE_ASM_ZONES and _base_asm_ok(_x):
        BASE_ASM[(_x["block"], _x["zone"])] += _x["area_sqft"]; BASE_ASM_N[(_x["block"], _x["zone"])] += 1
HOUSING_BASE = {"RH-1", "RH-2", "R-1", "R-2", "R-3", "R-4", "RC-1", "RC-2", "RC-3", "NC-1", "NC-2", "NC-3", "H"}
# 345-58B: the Paulus Hook Historic District north of York Street follows NC-3 uses and bulk (blocks 14301 and 14302)
PH_NORTH_OF_YORK = {"14301", "14302"}
NO_HOUSING = {"C", "G", "P/O", "I", "PI", "U", "M", "C/A", "DT", "HC", "N.J.S.E.A."}
# Redevelopment plans, WPD and the H zone have bespoke rules -> estimated from what has been built there.
EMPIRICAL = lambda x: x["redev"] or x["zone"] == "WPD"

# empirical cap per plan: 90th pct stories among buildings built 2000+ (else all buildings), min 3
by_zone = collections.defaultdict(list)
by_zone_new = collections.defaultdict(list)
for x in r:
    s = x.get("stories")
    if s and x["zone"]:
        by_zone[x["zone"]].append(s)
        if (x.get("yr_built") or 0) >= 2000:
            by_zone_new[x["zone"]].append(s)


def pct(a, q):
    return float(np.percentile(a, q)) if a else None


emp_cap = {}
for z, a in by_zone.items():
    new = by_zone_new.get(z, [])
    src = new if len(new) >= 5 else a
    emp_cap[z] = (max(3.0, round(pct(src, 90))), "built 2000+" if len(new) >= 5 else "all buildings", len(src))

# ---------------------------------------------------------------- historic context
hist_st = collections.defaultdict(list)
for x in r:
    if x["historic"] and x.get("stories"):
        hist_st[x["historic"]].append(x["stories"])
hist_med = {k: st.median(v) for k, v in hist_st.items()}
hist_p75 = {k: pct(v, 75) for k, v in hist_st.items()}

# ---------------------------------------------------------------- tax rate per land-sqft-story
def rate_of(x):
    s, a = x.get("stories"), x["area_sqft"]
    if not s or not a or a < 500 or x["billed"] <= 0:
        return None
    return x["billed"] / (a * s)


samples_h, samples_w, samples_c = collections.defaultdict(list), collections.defaultdict(list), []
recent = [x for x in r if (x.get("yr_built") or 0) >= 2000 and rate_of(x)]
# drop likely abated/PILOT buildings: rate < 30% of the city median of recent buildings
city_med0 = st.median(rate_of(x) for x in recent)
abated_cut = 0.3 * city_med0
for x in recent:
    rt = rate_of(x)
    if rt < abated_cut:
        continue
    samples_h[x.get("hood")].append(rt)
    samples_w[x.get("ward")].append(rt)
    samples_c.append(rt)
city_rate = st.median(samples_c)
hood_rate = {k: (st.median(v), len(v)) for k, v in samples_h.items() if len(v) >= 8}
ward_rate = {k: (st.median(v), len(v)) for k, v in samples_w.items() if len(v) >= 8}


def rate_for(x):
    if x.get("hood") in hood_rate:
        return hood_rate[x["hood"]][0], "neighborhood"
    if x.get("ward") in ward_rate:
        return ward_rate[x["ward"]][0], "ward"
    return city_rate, "city"


# plan land-rate cap (redevelopment plans, WPD, H): p90 billed per land sqft in the plan,
# excluding likely-abated recent buildings and slivers
plan_land = collections.defaultdict(list)
for x in r:
    if not x["zone"] or x["billed"] <= 0 or x["area_sqft"] < 500:
        continue
    rt = rate_of(x)
    if rt and (x.get("yr_built") or 0) >= 1995 and rt < abated_cut:
        continue
    plan_land[x["zone"]].append(x["billed"] / x["area_sqft"])
plan_rate = {z: (pct(v, 90), len(v)) for z, v in plan_land.items() if len(v) >= 5}

# ---------------------------------------------------------------- per-lot model
out = []
excluded = collections.Counter()
for x in r:
    z = x["zone"]
    vac = is_vacant(x)
    s = x.get("stories")
    cur = 0.0 if vac else s
    rec = {
        "block": x["block"], "lot": x["lot"], "addr": x.get("addr"), "owner": x.get("owner"),
        "bldg_desc": x.get("bldg_desc"), "hood": x.get("hood"), "ward": x.get("ward"),
        "zone": z, "zone_name": x["zone_name"], "redev": x["redev"], "zone_link": x["zone_link"],
        "historic": x["historic"], "area_sqft": x["area_sqft"], "billed": x["billed"],
        "stories": s, "units": x.get("units"), "yr_built": x.get("yr_built"),
        "vacant": vac, "lon": x["lon"], "lat": x["lat"],
    }
    if z is None:
        excluded["no zone"] += 1; continue
    if z in NO_HOUSING:
        excluded["zone does not allow housing"] += 1; continue
    if is_condo(x):
        excluded["condo"] += 1; continue
    nodata = cur is None
    if nodata and NOT_DEV_BASE.search(x.get("bldg_desc") or ""):
        excluded["street, rail, utility or park"] += 1; continue
    if UTIL_OWNER.search(x.get("owner") or ""):
        excluded["utility land"] += 1; continue
    if x["area_sqft"] < 500:
        excluded["sliver lot (<500 sf)"] += 1; continue

    if EMPIRICAL(x):
        if z not in emp_cap or z not in plan_rate:
            excluded["plan with too little data"] += 1; continue
        cap, cap_src, _ = emp_cap[z]
        cap_basis = f"estimated from plan: 90th pct of land tax rate ({plan_rate[z][1]} lots)"
    elif z in HOUSING_BASE:
        _zc = "NC-3" if (z == "H" and x["block"] in PH_NORTH_OF_YORK) else z
        cap = base_max_stories(_zc, x["area_sqft"])
        cap_basis = "zoning code" + (" (H district: 4 stories, 40 ft)" if _zc == "H" else
                                     " (Paulus Hook north of York St follows NC-3: 110 ft)" if _zc != z else "")
        # R-3 / R-4 / RC-2 heights step up with lot size; an older low-rise lot takes the height for the combined area of
        # such lots in its block and zone (user, Oct 2026), discounted for the assembly later (build_data, x0.75)
        if z in BASE_ASM_ZONES and _base_asm_ok(x) and BASE_ASM.get((x["block"], z), 0) > x["area_sqft"]:
            _ca = base_max_stories(z, BASE_ASM[(x["block"], z)])
            if _ca and _ca > (cap or 0):
                cap_basis += (f"; height for the {BASE_ASM[(x['block'], z)]:,.0f} sq ft that could be assembled with "
                              f"{BASE_ASM_N[(x['block'], z)] - 1} older lot(s) on this block ({cap} stories alone)")
                cap = _ca
    else:
        excluded["other"] += 1; continue

    # historic cap
    cap_hist = cap
    if x["historic"]:
        h = x["historic"]
        if vac:
            cap_hist = min(cap, round(hist_p75[h]))
        else:
            cap_hist = min(cap, max(cur if cur is not None else hist_med[h], hist_med[h]))

    # likely abated: recent, fully built, but paying far below the area rate
    rt = rate_of(x)
    abated = bool(rt and (x.get("yr_built") or 0) >= 1995 and rt < abated_cut)

    rate, rate_basis = rate_for(x)
    a = x["area_sqft"]
    if EMPIRICAL(x):
        pot = a * plan_rate[z][0]
        rate_basis = "plan land rate"
        # historic lots in a plan: build to district context at the neighborhood story rate
        pot_h = min(pot, a * cap_hist * rate) if x["historic"] else pot
    else:
        pot = a * cap * rate
        pot_h = a * cap_hist * rate
    # a lot can't lose taxes by building up: compare to current billed
    rec.update({
        "cap_stories": cap, "cap_stories_hist": cap_hist, "cap_basis": cap_basis,
        "util": None,
        "rate": round(rate, 3), "rate_basis": rate_basis,
        "potential": round(pot), "potential_hist": round(pot_h),
        "gap": round(max(0.0, pot - x["billed"])), "gap_hist": round(max(0.0, pot_h - x["billed"])),
        "exempt_now": x["billed"] == 0, "public_owner": bool(PUBLIC_RE.search(x.get("owner") or "")),
        "abated_likely": abated,
    })
    if nodata:
        # no story count: measure use of the lot by the current bill as a share of potential
        util = (x["billed"] / pot) if pot else 1
    else:
        util = (cur / cap) if cap else 1
    rec["util"] = round(min(util, 9.99), 3)
    rec["util_basis"] = "tax bill vs potential (no building data)" if nodata else "stories vs allowed"
    if (x.get("bldg_desc") or "").upper().startswith(("PROP", "PR.")) and not _not_started(x["block"], x["lot"], x.get("bldg_desc")):
        cat = "built out / recent"   # approved and under way (approved but not started: valued as open land below)
    elif (x.get("bldg_desc") or "").upper().startswith(("PROP", "PR.")):
        cat = "vacant / parking"     # approved but not started
    elif vac:
        cat = "vacant / parking"
    elif util <= 0.5 and not (abated and ((x.get("units") or 0) >= 5 or (x.get("stories") or 0) >= 4)) and (
            (x.get("yr_built") or 0) < 2000 or (util <= 0.3 and (x.get("stories") or 0) <= 2 and (x.get("units") or 0) < 5
             and (x.get("yr_built") or 0) < 2016 and not re.search(r"CHURCH|SCHOOL|TEMPLE|MOSQUE", (x.get("bldg_desc") or "") + (x.get("owner") or ""), re.I))):
        # built since 2000 still counts when it's a 1-2 story, non-residential use of a small share of the lot
        cat = "underbuilt"
    else:
        cat = "built out / recent"
    rec["category"] = cat
    out.append(rec)

json.dump(out, open("model.json", "w"))
json.dump({
    "city_rate": city_rate, "abated_cut": abated_cut, "hood_rate": hood_rate, "ward_rate": ward_rate,
    "emp_cap": emp_cap, "plan_rate": plan_rate, "hist_med": hist_med, "hist_p75": hist_p75, "excluded": excluded,
}, open("model_params.json", "w"), indent=1, default=str)

print("modeled", len(out), "excluded", dict(excluded))
print("city rate $/landsf/story", round(city_rate, 2), "abated cut", round(abated_cut, 2), "hoods", len(hood_rate))
site = [o for o in out if o["category"] != "built out / recent"]
priv = [o for o in site if not o["public_owner"] and not o["exempt_now"]]
for nm, grp in [("all candidate sites", site), ("private, taxed now", priv)]:
    print(nm, len(grp), "gap $M", round(sum(o["gap"] for o in grp)/1e6, 1), "with historic cap", round(sum(o["gap_hist"] for o in grp)/1e6, 1))
print(collections.Counter(o["category"] for o in out))
