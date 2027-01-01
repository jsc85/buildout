"""Pack candidate-site polygons + attributes, plus zoning/historic outlines, into compact JSON for the page."""
import sys as _csys, os as _cos; _csys.path.insert(0, _cos.path.join(_cos.path.dirname(_cos.path.abspath(__file__)), "core"))   # shared core
from approved import not_started as _not_started
from condo_owners import LABEL as CONDO_LABEL, load as _condo_sep; CONDO_SEP = _condo_sep()   # one unit owner isn't the building's owner
from owner_names import page as owner_page      # the public page names companies and public bodies only
import json, csv, collections, re, os, math

lots = json.load(open("lots.geojson"))["features"]
model = json.load(open("model.json"))
# NJ MOD IV 2026 tax list (Hudson County file): land / improvement assessed values, class, mailing address, exemption statutes
MODIV = json.load(open("core/data/modiv_lots.json"))["lots"] if os.path.exists("core/data/modiv_lots.json") else {}
zon = json.load(open("zoning.geojson"))["features"]
his = json.load(open("historic.geojson"))["features"]

geo = {}
dups = 0
for f in lots:
    k = (f["properties"]["block"], f["properties"]["lot"])
    if k in geo:
        dups += 1
    geo[k] = f["geometry"]

LON0, LAT0, Q = -74.13, 40.66, 1e5  # quantize to ~1 m


def ring_q(ring):
    out = []
    px = py = None
    for x, y in ring:
        qx, qy = round((x - LON0) * Q), round((y - LAT0) * Q)
        if (qx, qy) != (px, py):
            out += [qx, qy]
            px, py = qx, qy
    return out


def geom_q(g, holes=False):
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    return [[ring_q(r) for r in (p if holes else p[:1])] for p in polys]


# ward boundaries (user-supplied KML, wards 1-6)
import re as _re, xml.etree.ElementTree as _ET
from matplotlib.path import Path as _Path
_ns = {"k": "http://www.opengis.net/kml/2.2"}
WARDS = []
for pm in _ET.parse("core/data/ward_map.kml").getroot().iter("{http://www.opengis.net/kml/2.2}Placemark"):
    name = pm.find("k:name", _ns).text.strip()
    pts = [tuple(map(float, c.split(",")[:2])) for c in pm.find(".//k:coordinates", _ns).text.split()]
    WARDS.append((name, pts, _Path(pts)))
# the KML numbers wards 1-6; relabel to the city's letters (matches the tax data's ward field)
_LET = {"1": "E", "2": "A", "3": "B", "4": "C", "5": "D", "6": "F"}
WARDS = [("Ward " + _LET[_re.sub(r"\D", "", n)], pts, p) for n, pts, p in WARDS]
WARDS.sort(key=lambda w: w[0])
def ward_of(lon, lat):
    for i, (_, _, p) in enumerate(WARDS):
        if p.contains_point((lon, lat)):
            return i + 1
    # outside every polygon (piers, edges): nearest boundary vertex
    best = min(((lon - x) ** 2 * 0.58 + (lat - y) ** 2, i) for i, (_, pts, _) in enumerate(WARDS) for x, y in pts)
    return best[1] + 1
# Lot wards and ward outlines are shared with the revaluation map (Oct 28): each parcel's own ward on the city parcel map,
# except where a large parcel is split by the ward line, which then follows the ward map (core/ward_grid.py; outlines
# traced by the revaluation model, core/out/shapes.json). The KML alone had run the lines across Liberty State Park, missed land along Paterson
# Plank Rd, and is half a block off along some streets.
import sys as _sys; _sys.path.insert(0, "core")
from ward_grid import LOT_OVERRIDE as _WFIX
_WIDX = {w[0]: i + 1 for i, w in enumerate(WARDS)}
def lot_ward(m):
    k = f"{m['block']}-{m['lot']}"
    w = _WFIX.get(k) or m.get("ward")
    if w in ("A", "B", "C", "D", "E", "F"): return _WIDX["Ward " + w]
    return ward_of(m["lon"], m["lat"]) if m.get("lon") is not None else 0
for m in model:
    m["ward_map"] = WARDS[lot_ward(m) - 1][0] if m.get("lon") is not None else None

# Jersey City Redevelopment Agency land is shown with private sites (user): it's held for redevelopment
JCRA = _re.compile(r"(JERSEY CITY|J\.?\s?C\.?)\s*REDEV|\bJCRA\b", _re.I)

_fp = json.load(open("featured_public.json"))
SHOW_PUBLIC = {k for g, v in _fp.items() if not g.startswith("_") for k in v}
_lr = json.load(open("leased_retail.json"))
LEASED = {k for g, v in _lr.items() if not g.startswith("_") for k in v}
SHOW_KIND = {k: (2 if "NJ Transit" in g else 3) for g, v in _fp.items() if not g.startswith("_") for k in v}

from public_rules import excluded_public
for m in model:
    m["excluded_public"] = excluded_public(m.get("owner"), m.get("bldg_desc"), m["block"], m["lot"], m["public_owner"] or m["exempt_now"],
                                           m.get("district"))
# ---- audit screens (Oct 2026 audit) ----------------------------------------------------------------------------
def _zero(m, why, rz_too=False):
    for key in ("gap", "gap_hist", "gap_bonus"):
        m[key] = 0
    if rz_too:
        m["rz_upside"] = 0
    m["category"] = "built out / recent"
    m["cap_basis"] = (m.get("cap_basis") or "") + "; " + why
# Hospitals the tax roll still describes as hospitals but that have closed: counted as redevelopment sites under their
# zoning (Oct 29, user). Christ Hospital closed Mar 14, 2026 after the court denied the city's emergency injunction; the
# Medical zone allows senior housing and assisted living up to 10 stories (the city's Dec 2025 ban was struck down
# June 5, 2026). Risks: the city has said it may use eminent domain to reopen a hospital, and the State's review of
# the closure (certificate of need, public hearing) was still open in July 2026.
CLOSED_HOSPITALS = {("6901", "18.01"): "Christ Hospital closed Mar 14, 2026: counted in full as a senior-housing site under the "
                    "Medical zone, since the building stands empty (the city has said it may seek eminent domain to reopen a hospital; State review of the closure pending)"}
AUDIT_KEEP = {("11603", "6")}   # 444 Washington Blvd (Avalon Cove): kept as a redevelopment site per user
ACCESSORY_GARAGE = re.compile(r"^\d+\s?U-PARK", re.I)   # garage serving an apartment complex, e.g. "144U-PARKING"
INDUSTRIAL_PLAN = re.compile(r"Industrial", re.I)
# Liberty Harbor Redevelopment Plan: the industrial park by Liberty State Park (Theodore Conrad Dr, Burma Rd, McGovern Dr,
# Edward Hart Dr, Caven Point Rd) is its Industrial District, where housing isn't permitted (plan Sec. III; Liberty Storage
# v. JC Planning Board, App. Div. 2024). District from the city's redevelopment-district layer. The Science and Technology
# district (Liberty Science Center / SciTech Scity) and the Residential Mixed Use overlay (Liberty National) are kept.
def _lh_districts():
    import numpy as _np
    from matplotlib.path import Path as _P
    items_ = []
    for f in json.load(open("redev.geojson"))["features"]:
        if f["properties"]["RDP_NAME"].strip() != "Liberty Harbor" or not f.get("geometry"): continue
        g = f["geometry"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for p in polys: items_.append((f["properties"]["ZONES"].strip(), _P(_np.asarray(p[0])[:, :2])))
    return items_
_LH = _lh_districts()
def lh_district(m):
    return next((z for z, p in _LH if m.get("lon") is not None and p.contains_point((m["lon"], m["lat"]))), None)
n_aud = collections.Counter()
# Under construction (Oct 2026 tax audit): towers already being built are future ratables, not untapped capacity, in
# either view. MOD IV descriptions PROP./PR. (proposed) or FOUNDATION, plus sites with construction under way in 2025-26
# reports whose roll entry still reads vacant or was renumbered.
UNDER_CONSTRUCTION = {
    ("9404", "34"): "808 Pavonia Ave (Artwalk Towers, earthwork 2025)", ("9404", "35"): "808 Pavonia Ave (Artwalk Towers)",
    ("10601", "39"): "808 Pavonia Ave (Artwalk Towers)", ("11603", "29"): "20 Columbus Dr (Harborside 4, ground broken Jan 2026)",
    ("14502", "13"): "50 Hudson St (Tishman Speyer, rising, due 2028)", ("7302", "3.18"): "20 Long Slip (LeFrak, under way)",
    ("15801", "24"): "250 Morris Blvd (vertical 2026)", ("11612", "1"): "107 Morgan St (LCOR, pile driving 2026)",
    ("14205", "13"): "195 Grand St (pile driving 2026)", ("11603", "27"): "242 Hudson St (Harborside 8, piling began Jul 2025)",
    ("9404", "41"): "12 Bryan Pl, same owner as 808 Pavonia Ave (Artwalk Towers)",
    ("17403", "1"): "359-361 Johnston Ave (6 stories, 35 homes; permit May 2026, foundation and slab passed)",
    ("17403", "2"): "359-361 Johnston Ave (same building)",
    ("14205", "10.01"): "177 Grand St (former Golden Cicada, two towers, pile driving 2026)",
}
# Every project the schedule lists as under construction (projects/under_construction.py; user, Dec 22, 2026)
_UCJ = json.load(open("under_construction.json")) if os.path.exists("under_construction.json") else {}
_UCP = {}
for _k, _v in _UCJ.items():
    _bl = tuple(_k.split("-", 1))
    if _v["share"] >= 1: UNDER_CONSTRUCTION.setdefault(_bl, f"{_v['project']} ({_v['homes']:,.0f} homes{', finished ' + _v['finished'] if _v.get('finished') else ''})")
    else: _UCP[_bl] = _v
UC_DESC = re.compile(r"^(PROP|PR\.|FOUNDATION)", re.I)
for m in model:
    k_ = (m["block"], m["lot"])
    if k_ in UNDER_CONSTRUCTION or (UC_DESC.match(m.get("bldg_desc") or "") and not _not_started(m["block"], m["lot"], m.get("bldg_desc"))):
        if m["category"] != "built out / recent" or m.get("rz_upside") or m.get("gap"):
            _zero(m, "under construction: " + UNDER_CONSTRUCTION.get(k_, m.get("bldg_desc") or ""), rz_too=True)
            m["rz_potential"] = m.get("billed"); n_aud["under construction"] += 1
    elif k_ in _UCP:      # part of a large site: only the homes being built come out
        _s = 1 - _UCP[k_]["share"]
        for key in ("gap", "gap_hist", "gap_bonus", "potential", "potential_hist", "potential_bonus"):
            if m.get(key): m[key] = round(m[key] * _s)
        if m.get("homes_est"): m["homes_est"] = round(m["homes_est"] * _s, 1)
        m["cap_basis"] = (m.get("cap_basis") or "") + f"; under construction and left out: {_UCP[k_]['project']}, {_UCP[k_]['note']}"
        n_aud["part under construction"] += 1
# Land that serves neighbours rather than standing alone (Oct 2026 tax audit): common land of a homeowners or condo
# association, small driveways (access for adjacent lots), and small vacant / parking lots owned by the owner of an
# apartment building (20+ homes) on the same block, i.e. that building's parking or yard. The master developer at
# Newport (Newport Centre) is left out of the last test: its vacant lots are future phases.
# Community land the owner name doesn't flag (user, Oct 2026): Society Hill II at Droyers Point - its recreation center
# (26102-12, no tax bill) and the small vacant strip beside it (26102-13), both owned by the community's entity.
COMMON_EXTRA = {("26102", "12"), ("26102", "13")}
_own = lambda o: re.sub(r"[%].*|C/O.*|[^A-Z0-9 ]", "", (o or "").upper()).strip()
_apt_owner = collections.defaultdict(set)
for m in model:
    if (m.get("units") or 0) >= 20 and not UC_DESC.match(m.get("bldg_desc") or "") and _own(m.get("owner")):
        _apt_owner[m["block"]].add(_own(m.get("owner")))
for m in model:
    if (m["block"], m["lot"]) in AUDIT_KEEP or m.get("approved") or (m["category"] == "built out / recent" and not m.get("rz_upside")):
        continue
    d_, o_ = (m.get("bldg_desc") or "").upper(), (m.get("owner") or "").upper()
    if re.search(r"HOMEOWNER|CONDO\w*\s+ASSOC|\bH\.?O\.?A\b", o_) or d_.startswith("COMMON") or (m["block"], m["lot"]) in COMMON_EXTRA:
        _zero(m, "common land of a homeowners or condo association: not a development site", rz_too=True); n_aud["association common land"] += 1
    elif "DRIVEWAY" in d_ and (m.get("area_sqft") or 0) < 10000:
        _zero(m, "driveway serving adjacent lots: not a development site", rz_too=True); n_aud["driveway"] += 1
    elif (m["category"] == "vacant / parking" and (m.get("area_sqft") or 0) <= 25000 and "NEWPORT CENTRE" not in o_
          and not _not_started(m["block"], m["lot"], m.get("bldg_desc"))
          and _own(o_) in _apt_owner.get(m["block"], ())):
        _zero(m, "parking or open space of the same owner's apartment building on this block: not counted", rz_too=True)
        n_aud["accessory to apartment building"] += 1
# Public landmarks kept for reuse (user, Oct 2026): the Hudson & Manhattan Railroad Powerhouse (350 Washington St; PATH
# substation inside, building passing to the city for an arts center) and the Loew's Jersey Theatre (54 Journal Sq;
# city-owned operating venue). Neither is a teardown site, so no value in either view.
# Plan open-space districts (Oct 2026 audit of the district layer): lots whose current (most recently drawn) plan
# district is a park or open-space district can't be built on, whichever plan rules apply to the rest of the plan.
import districts as _DST
_OPEN_DIST = re.compile(r"OPEN SPACE|PARK ZONE|^PARK$|WATERFRONT RECREATION", re.I)
for m in model:
    if m.get("lon") is None or m.get("approved") or not (m.get("gap") or m.get("rz_upside") or m.get("gap_hist")):
        continue
    od_ = next((f"{pl_} plan, {z_} district" for pl_, (z_, _) in _DST.winning(m["lon"], m["lat"]).items()
                if _OPEN_DIST.search(z_) and "OVERLAY" not in z_.upper() and "/I" not in z_
                and (m["zone"].replace("Morris", "Moris") == pl_.replace("Morris", "Moris")   # the lot's own plan, or a
                     or (_DST.DATE.get(m["zone"]) or 9e15) < (_DST.DATE.get(pl_) or 0))), None)   # newer plan over an older one
    if od_:
        _zero(m, f"in the {od_}: not a development site", rz_too=True); n_aud["plan open-space district"] += 1
        print("  open-space district", m["block"], m["lot"], m.get("addr"), od_)
LANDMARKS = {("11609", "1"): "Powerhouse (Hudson & Manhattan Railroad Powerhouse)", ("10601", "41"): "Loew's Jersey Theatre"}
for m in model:
    lm_ = LANDMARKS.get((m["block"], m["lot"]))
    if lm_ and (m.get("gap") or m.get("rz_upside") or m.get("gap_hist")):
        _zero(m, f"public landmark kept for reuse ({lm_}): not a development site", rz_too=True); n_aud["landmark"] += 1
# Newport marina (user's local source, Oct 2026): 500 Washington Blvd is the operating Newport Yacht Club & Marina
# (docks and clubhouse on the basin) and 510 Washington Blvd is the marina's landside strip along the basin. Neither is
# a development site. (The Newport Helistop at 2 Sixth St stays in: LeFrak calls that pier parcel "slated for future
# development", Pier 6 approval, Mar 2022.)
MARINA = {("7302", "53"): "Newport Yacht Club & Marina docks and clubhouse", ("7302", "52"): "landside strip of the Newport marina basin",
          ("7302", "43.01"): "underwater lot made of bulkhead-edge strips and open water between the Newport piers",
          ("7302", "3.03"): "Newport Green, a developer-owned public park (636 Washington Blvd; listed on the tax roll as vacant land)",
          ("7302", "15"): "Pier 202 east of Newport Green (user, Oct 2026: not buildable)",
          ("7302", "5"): "Pier 200, Newport Pier Park east of Newport Green (user, Oct 2026: not buildable; replaces the earlier 100-home interior assumption)",
          ("7203", "4"): "Port Authority land at the Holland Tunnel exit (14th & Provost)",
          ("7203", "1"): "Port Authority land at the Holland Tunnel exit (236 Provost St)",
          ("7203", "3"): "State of New Jersey land at the Holland Tunnel exit (14th & Provost; 5,140 sq ft on the tax roll, the rest of the map shape is tunnel roadway; neighbours are Port Authority and state tunnel parcels)"}
for m in model:
    mr_ = MARINA.get((m["block"], m["lot"]))
    if mr_ and (m.get("gap") or m.get("rz_upside") or m.get("gap_hist")):
        _zero(m, f"{mr_}: not a development site", rz_too=True); n_aud["marina / tunnel"] += 1
# Rail, highway, canal-bed and transit land (user-approved review, Nov 24, 2026): strips and rights-of-way that
# can't hold a building. Rail: cuts and embankments (Bergen Arches, Sixth Street Embankment / Harsimus Branch, Waldo Ave
# and Academy St cuts, National Docks line); kept: 51 Journal Sq (approved tower) and the Central Railroad lots in Canal
# Crossing (developer land inside the plan's block counts). Highway: NJDOT and Turnpike Authority land (ramps, the Route
# 139 cut, the Holland Tunnel approach, Turnpike Extension), none known to be declared surplus.
# Dec 22, 2026 re-check (user): taken back off this list: the Liberty State Park station park-and-ride (15802-3, -4, -6,
# -22, -24; NJDOT on the tax list, but NJ Transit asked for developers Nov 5, 2026) and two Redevelopment Agency strips
# inside Canal Crossing's block counts (21501-19.01, part of approved Phase 1; 24301-1.02). Every other lot was re-checked.
# 6102-3 and 6002-6: NJ Transit rail property per a recorded easement (Bk 9876 Pg 265; Dec 23, 2026).
# Not settled, still left out: 6001-37, 7202-3 and 26102-5 (NJDOT, "vacant land", wide enough to build on).
NOT_SITE = {
    ("10901", "118"): "rail right-of-way (cut, embankment or line)",
    ("10901", "48"): "rail right-of-way (cut, embankment or line)",
    ("10901", "68"): "rail right-of-way (cut, embankment or line)",
    ("10901", "92"): "rail right-of-way (cut, embankment or line)",
    ("10901", "93"): "rail right-of-way (cut, embankment or line)",
    ("12504", "10"): "rail right-of-way (cut, embankment or line)",
    ("15702", "3"): "rail right-of-way (cut, embankment or line)",
    ("5304", "11"): "rail right-of-way (cut, embankment or line)",
    ("5304", "23"): "rail right-of-way (cut, embankment or line)",
    ("5304", "24"): "rail right-of-way (cut, embankment or line)",
    ("5304", "25"): "rail right-of-way (cut, embankment or line)",
    ("5304", "26"): "rail right-of-way (cut, embankment or line)",
    ("5304", "27"): "rail right-of-way (cut, embankment or line)",
    ("6102", "8"): "rail right-of-way (cut, embankment or line)",
    ("6502", "9"): "rail right-of-way (cut, embankment or line)",
    ("6701", "2"): "rail right-of-way (cut, embankment or line)",
    ("6902", "14"): "rail right-of-way (cut, embankment or line)",
    ("6902", "2"): "rail right-of-way (cut, embankment or line)",
    ("6902", "3"): "rail right-of-way (cut, embankment or line)",
    ("6902", "31"): "rail right-of-way (cut, embankment or line)",
    ("6902", "35"): "rail right-of-way (cut, embankment or line)",
    ("6902", "5"): "rail right-of-way (cut, embankment or line)",
    ("6902", "8"): "rail right-of-way (cut, embankment or line)",
    ("8401", "2"): "rail right-of-way (cut, embankment or line)",
    ("9801", "1"): "rail right-of-way (cut, embankment or line)",
    ("17203", "6"): "state highway / Turnpike land",
    ("18002", "1"): "state highway / Turnpike land",
    ("24202", "6.02"): "state highway / Turnpike land",
    ("26102", "5"): "state highway / Turnpike land",
    ("26703", "18"): "state highway / Turnpike land",
    ("3101", "17"): "state highway / Turnpike land",
    ("5301", "37"): "state highway / Turnpike land",
    ("5301", "38"): "state highway / Turnpike land",
    ("5301", "41"): "state highway / Turnpike land",
    ("5402", "43"): "state highway / Turnpike land",
    ("5802", "40"): "state highway / Turnpike land",
    ("5804", "4"): "state highway / Turnpike land",
    ("6001", "37"): "state highway / Turnpike land",
    ("6002", "2"): "state highway / Turnpike land",
    ("6002", "6"): "state highway / Turnpike land",
    ("6102", "3"): "state highway / Turnpike land",
    ("7202", "3"): "state highway / Turnpike land",
    ("7402", "2"): "state highway / Turnpike land",
    ("7403", "1"): "state highway / Turnpike land",
    ("9801", "16"): "state highway / Turnpike land",
    ("9801", "17"): "state highway / Turnpike land",
    ("9801", "18"): "state highway / Turnpike land",
    ("9801", "2"): "state highway / Turnpike land",
    ("9801", "3"): "state highway / Turnpike land",
    ("9801", "4"): "state highway / Turnpike land",
    ("9806", "1"): "state highway / Turnpike land",
    ("27804", "13"): "Morris Canal bed strip in Greenville (Redevelopment Agency, 51 ft wide, 2,500 ft long): greenway land",
    ("15901", "21.02"): "NJ Transit light rail right-of-way on Marin Blvd",
    ("10803", "28"): "Port Authority (PATH) strip on Baldwin Ave, 15 ft wide",
    ("5301", "40"): "city strip on Tonnele Ave, 19 ft wide",
    ("21901", "4"): "Redevelopment Agency strip along the Hackensack River, 37 ft wide",
}
for m in model:
    ns_ = NOT_SITE.get((m['block'], m['lot']))
    if ns_ and not os.environ.get('MAYNARD_KEEP_NOT_SITE') and (m.get('gap') or m.get('rz_upside') or m.get('gap_hist')):
        _zero(m, f'{ns_}: not a development site', rz_too=True); n_aud['rail / highway / canal strip'] += 1
# Strips buildable only together with neighbours (Nov 24, 2026 review): values kept, labelled.
COMBINE_ONLY = {('20703', '3.01'): 'Yale Ave paper street (unbuilt street bed, 78 ft wide), owned by the Water Street developer',
    ('20701', '4'): '650 Route 440, 31 ft wide, beside the Water Street lots',
    ('8001', '22'): '14 Lott St, 13 ft wide: buildable only with 16 Lott St', ('8001', '23'): '16 Lott St, 13 ft wide: buildable only with 14 Lott St'}
for m in model:
    co_ = COMBINE_ONLY.get((m['block'], m['lot']))
    if co_: m['cap_basis'] = (m.get('cap_basis') or '') + f'; buildable only combined with neighbouring lots ({co_})'
# Narrow land the assessor values at a fraction of nearby vacant land (walkways, canal beds, road medians, riparian
# strips): vacant / parking lots of 3,000 sq ft+ whose land is assessed under 15% of the zone's median vacant land value
# per sq ft and whose average width is under 60 ft. Plan block sites with their own home counts are left alone.
_vac = collections.defaultdict(list)
for m in model:
    md_ = MODIV.get(f'{m["block"]}-{m["lot"]}')
    if m["category"] == "vacant / parking" and md_ and md_[0] > 0 and (m.get("area_sqft") or 0) >= 3000:
        _vac[m["zone"]].append(md_[0] / m["area_sqft"])
import viability as _v0
_vmed = {z_: sorted(v_)[len(v_) // 2] for z_, v_ in _vac.items() if len(v_) >= 3}
_geomap = {(f["properties"]["block"], f["properties"]["lot"]): f.get("geometry") for f in lots}
def _avg_width(g):
    if not g: return 0
    best = 0
    for p in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        a_, per_ = _v0.area_perim(_v0.to_xy(p[0]))
        if per_: best = max(best, 2 * a_ / per_ * 3.28084)
    return best
for m in model:
    md_ = MODIV.get(f'{m["block"]}-{m["lot"]}'); z_ = m["zone"]
    if (m["category"] != "vacant / parking" or not md_ or z_ not in _vmed or (m.get("area_sqft") or 0) < 3000
            or m.get("homes_est") or not (m.get("gap") or m.get("rz_upside") or m.get("gap_hist"))
            or _not_started(m["block"], m["lot"], m.get("bldg_desc")) or m.get("approved")):
        continue
    r_ = (md_[0] / m["area_sqft"]) / _vmed[z_]
    if r_ < 0.15 and _avg_width(_geomap.get((m["block"], m["lot"]))) < 60:
        _zero(m, f"narrow land assessed at {r_:.0%} of the zone's typical vacant land value (walkway, canal bed, median or similar strip): not buildable", rz_too=True)
        n_aud["low-value strip"] += 1
# Roll "facility" field (Oct 2026 audit): lots described as vacant land whose 2026 tax-roll facility shows a use -
# rail or light-rail track, road, traffic island, footpath, sewer or water works, park, playground or recreation
# field, or a school, church or storage building carrying building value - are in use, not open sites. Station
# parking described as a parking lot stays (featured NJ Transit parking).
_FAC_USE = re.compile(r"RAILROAD|LIGHT RAIL|^ROAD$|TRAFFIC ISLAND|FOOTPATH|SEWER|SEWAGE|WATER SUPPLY|PARK$|PLAYGROUND|RECREATION", re.I)
_FAC_BLDG = re.compile(r"SCHOOL|CHURCH|CONVENT|STORAGE BLDG|COMMERCIAL BLDG|OFFICE BLDG|UTILITY BLDG", re.I)
_FAC = {_k: (_v[7], _v[1] or 0) for _k, _v in MODIV.items() if len(_v) > 7 and _v[7]}
for m in model:
    fc_ = _FAC.get(f'{m["block"]}-{m["lot"]}')
    if not fc_ or m["category"] != "vacant / parking" or not (m.get("gap") or m.get("rz_upside") or m.get("gap_hist")):
        continue
    d_ = (m.get("bldg_desc") or "").upper()
    if (_FAC_USE.search(fc_[0]) and not ("RAILROAD" in fc_[0].upper() and re.search(r"PARK|PAVED", d_))) or (_FAC_BLDG.search(fc_[0]) and fc_[1] >= 100000):
        _zero(m, f"tax roll lists this lot's use as {fc_[0].lower()}: in use, not an open site", rz_too=True)
        n_aud["roll use: " + fc_[0].lower()[:20]] += 1
# Long thin open land (Oct 2026 audit: Newport's Pier 203, Liberty Harbor's street beds, the Van Vorst St strip by the
# light rail): vacant / parking / pier lots whose main piece averages under 42 ft wide and runs more than 8x as long
# as it is wide (8,000 sq ft+), or averages under 16 ft wide and runs 150 ft or more, or averages under 8 ft wide. Narrow
# lots with an existing building are left alone (they're built on), as are plan block sites with their own home counts.
OPEN_DESC = re.compile(r"^(VACANT|PAVED|PARKING|PT\.PAVED|FENCED|PIER|UNDERWATER|LOT\b)|^$", re.I)
for m in model:
    if (m.get("homes_est") or m.get("approved") or not (m.get("gap") or m.get("rz_upside") or m.get("gap_hist"))
            or not (m["category"] == "vacant / parking" or OPEN_DESC.search((m.get("bldg_desc") or "").strip()))):
        continue
    g_ = _geomap.get((m["block"], m["lot"]))
    if not g_: continue
    pp = [g_["coordinates"]] if g_["type"] == "Polygon" else g_["coordinates"]
    big = max(pp, key=lambda p: _v0.area_perim(_v0.to_xy(p[0]))[0]); xy_ = _v0.to_xy(big[0])
    a_, per_ = _v0.area_perim(xy_); a_ *= 10.7639; per_ *= 3.28084
    if not per_: continue
    ew_ = 2 * a_ / per_; long_ = _v0.min_rect(xy_)[1] * 3.28084
    if (a_ >= 8000 and ew_ < 42 and long_ / ew_ > 8) or (ew_ < 16 and long_ >= 150) or ew_ < 8:
        _zero(m, f"long thin strip (about {ew_:.0f} ft wide on average, {long_:,.0f} ft long): not buildable", rz_too=True)
        n_aud["long thin strip"] += 1
for m in model:
    k_ = (m["block"], m["lot"]); u_ = m.get("units") or 0; ac_ = (m.get("area_sqft") or 0) / 43560
    if k_ in AUDIT_KEEP or m["category"] == "built out / recent" and not m.get("rz_upside"):
        continue
    if (m["category"] != "built out / recent" and not _not_started(m["block"], m["lot"], m.get("bldg_desc")) and not m.get("approved")
            and ((u_ >= 50 and ac_ and u_ / ac_ >= 100) or (m.get("stories") or 0) >= 10)):
        # occupied dense apartment buildings and existing towers: same screen the rezoning view uses
        if k_ == ("11603", "20"):
            # 1 Harborside Place: the plan allows 4-story additions on the existing 8-story buildings, so count only those
            pot_ = round(m["billed"] * 12 / 8)
            m["potential"] = m["potential_hist"] = m["potential_bonus"] = pot_
            m["gap"] = m["gap_hist"] = m["gap_bonus"] = round(max(0, pot_ - m["billed"]))
            m["cap_basis"] = (m.get("cap_basis") or "") + "; occupied 296-home building: only the plan's 4-story additions counted (bill x 12/8)"
            n_aud["additions only"] += 1
        else:
            _zero(m, "occupied dense apartment building or existing tower: not counted as a redevelopment site"); n_aud["dense / tower"] += 1
    elif m["category"] != "built out / recent" and re.search(r"HOSPITAL", m.get("bldg_desc") or "", re.I) \
            and (m["block"], m["lot"]) not in CLOSED_HOSPITALS:
        _zero(m, "operating hospital: not counted as a redevelopment site", rz_too=True); n_aud["hospital"] += 1
    elif (m["block"], m["lot"]) in CLOSED_HOSPITALS:
        m["cap_basis"] = (m.get("cap_basis") or "") + "; " + CLOSED_HOSPITALS[(m["block"], m["lot"])]; n_aud["closed hospital"] += 1
    elif m["category"] != "built out / recent" and ACCESSORY_GARAGE.search(m.get("bldg_desc") or ""):
        _zero(m, "garage serving an existing apartment complex: not counted"); n_aud["accessory garage"] += 1
    elif m["category"] != "built out / recent" and m["zone"] == "Liberty Harbor" and lh_district(m) == "Industrial":
        _zero(m, "Liberty Harbor plan Industrial District (no housing): left out, like industrial zones", rz_too=True); n_aud["industrial plan"] += 1
    elif m["category"] != "built out / recent" and m.get("redev") and INDUSTRIAL_PLAN.search(m.get("zone") or "") and m["zone"] != "Grand Jersey":
        _zero(m, "industrial redevelopment plan (no housing): left out, like industrial zones"); n_aud["industrial plan"] += 1
# Urban-renewal entities (owner named "... Urban Renewal" / "U.R."): in New Jersey these are formed to receive a
# long-term tax exemption, so their projects are valued as PILOTs at the Canal Crossing ratio (57% of regular taxes).
UR_OWNER = re.compile(r"\bU\.\s?R\.|URBAN RENEW|\bU/R\b", re.I)
UR_RATIO = 0.57
# An urban-renewal entity that already owns an older building now paying full taxes (no exemption on the 2026 roll)
# is an old entity whose PILOT has run out, not a developer lining up a new one: its vacant land is valued at full tax.
_ur_norm = lambda o: re.sub(r"[%].*|C/O.*|[^A-Z ]", "", (o or "").upper()).split(" U")[0].strip()[:18]
UR_OLD = set()
for m in model:
    md_ = MODIV.get(f'{m["block"]}-{m["lot"]}')
    if (UR_OWNER.search(m.get("owner") or "") and md_ and not md_[4] and (md_[1] or 0) > 0
            and str(md_[5] or "").isdigit() and 1800 < int(md_[5]) < 2000):
        UR_OLD.add(_ur_norm(m.get("owner")))
n_urold = 0
for m in model:
    if (m["block"], m["lot"]) in AUDIT_KEEP or m.get("pilot_assumed") or not UR_OWNER.search(m.get("owner") or ""):
        continue
    if _ur_norm(m.get("owner")) in UR_OLD:
        m["cap_basis"] = (m.get("cap_basis") or "") + "; owner is an older urban-renewal entity whose existing building now pays full taxes: no PILOT assumed"
        n_urold += 1
        continue
    if m["category"] != "built out / recent" or m.get("rz_upside"):
        for key in ("potential", "potential_hist", "potential_bonus"):
            if m.get(key): m[key] = round(m[key] * UR_RATIO)
        m["gap"] = round(max(0, m["potential"] - m["billed"])) if m["category"] != "built out / recent" else 0
        m["gap_hist"] = round(max(0, m["potential_hist"] - m["billed"])) if m["category"] != "built out / recent" else 0
        m["gap_bonus"] = round(max(0, (m.get("potential_bonus") or 0) - m["billed"])) if m["category"] != "built out / recent" else 0
        if m.get("rz_upside"): m["rz_upside"] = round(m["rz_upside"] * UR_RATIO)
        if m.get("rz_potential"): m["rz_potential"] = round(m["rz_potential"] * UR_RATIO)
        note = f"; owned by an urban-renewal entity: PILOT assumed at {UR_RATIO:.0%} of regular taxes"
        m["cap_basis"] = (m.get("cap_basis") or "") + note
        if m.get("rz_basis"): m["rz_basis"] += note
        m["pilot_assumed"] = True; n_aud["urban renewal PILOT"] += 1
print("audit screens", dict(n_aud), "old UR entities", sorted(UR_OLD), n_urold)
# ---- multi-piece lots: drop remnant slivers (Oct 2026) ------------------------------------------------------------
# Some tax lots are stored as several separate pieces, often a main parcel plus thin remnants left on the other side of
# a realigned street. Pieces under 1,500 sq ft or under 15 ft wide can't be built on: they're left off the map and the
# lot's value is scaled to its buildable pieces.
import viability as _v0
REMNANT = {}
for f in lots:
    g_ = f.get("geometry")
    if not g_ or g_["type"] != "MultiPolygon":
        continue
    k_ = (f["properties"]["block"], f["properties"]["lot"])
    keep, tot_a, keep_a = [], 0.0, 0.0
    for p in g_["coordinates"]:
        xy = _v0.to_xy(p[0]); a_, per_ = _v0.area_perim(xy); a_ *= 10.7639; per_ *= 3.28084
        w_ = _v0.min_rect(xy)[0] * 3.28084
        ew_ = 2 * a_ / per_ if per_ else 0   # average width: catches long bent strips that fool the bounding-rectangle test
        tot_a += a_
        if a_ >= 1500 and w_ >= 15 and ew_ >= 15 and not (a_ >= 5000 and ew_ < 22):
            keep.append(p); keep_a += a_
    if len(keep) < len(g_["coordinates"]):
        REMNANT[k_] = (keep_a / tot_a if tot_a else 1.0, len(g_["coordinates"]) - len(keep))
        if keep: geo[k_] = {"type": "MultiPolygon", "coordinates": keep}
n_rem = 0
for m in model:
    r_ = REMNANT.get((m["block"], m["lot"]))
    if not r_ or r_[0] > 0.98:
        continue
    if r_[0] == 0:
        _zero(m, f"all {r_[1]} pieces of this lot are thin strips (under ~15-22 ft average width) or under 1,500 sq ft: not buildable", rz_too=True)
        n_rem += 1; continue
    for key in ("gap", "gap_hist", "gap_bonus", "rz_upside"):
        if m.get(key): m[key] = round(m[key] * r_[0])
    note = f"; {r_[1]} unbuildable remnant piece(s) of this lot left out: value x{r_[0]:.2f} (buildable share of its area)"
    m["cap_basis"] = (m.get("cap_basis") or "") + note
    if m.get("rz_basis"): m["rz_basis"] += note
    n_rem += 1
print("multi-piece lots trimmed", len(REMNANT), "value-scaled", n_rem)

# ---- lot geometry: can the lot hold what it's valued for, alone or combined with neighbours? (viability.py) -------
# not_viable (sliver / tiny lot, even combined): no value. midrise_only (valued as a tower but too small or narrow for
# one even combined): x0.4. assemble_mixed (works only combined with adjacent candidate lots of other owners): x0.75
# for assembly cost and holdouts. assemble_same (combined with the same owner's adjacent lots): no discount.
import viability as _via
_cand = {f'{m["block"]}-{m["lot"]}': m for m in model if not m["excluded_public"]
         and (((m.get("gap_hist") or 0) > 0 and m["category"] != "built out / recent") or (m.get("rz_upside") or 0) > 0)}
_pool = {f'{m["block"]}-{m["lot"]}': m for m in model if not m["excluded_public"] and (m.get("yr_built") or 0) < 2000
         and (m.get("stories") or 0) < 6 and (m.get("units") or 0) < 20 and (m.get("bldg_desc") or "").upper() != "COMMON AREA"
         and "CONDO" not in (m.get("owner") or "").upper()}
VIA = _via.assess(_cand, lots, _pool)
json.dump(VIA, open("viability.json", "w"))
VIA_F = {"not_viable": 0.0, "midrise_only": _via.MIDRISE_SHARE, "assemble_mixed": 0.75, "assemble_same": 1.0}
VIA_NOTE = {"not_viable": "lot too small or narrow to build on, even combined with its neighbours",
            "midrise_only": "too small or narrow for a tower even combined with its neighbours: valued as mid-rise",
            "assemble_mixed": "buildable only combined with nearby lots of other owners (assembly cost and holdouts)",
            "assemble_same": "buildable combined with the same owner's adjacent lots"}
n_via = collections.Counter()
for m in model:
    v_ = VIA.get(f'{m["block"]}-{m["lot"]}')
    if not v_ or v_["status"] == "ok":
        continue
    f_ = VIA_F[v_["status"]]
    if m.get("homes_est") and m["zone"] in ("Canal Crossing", "Bayfront I", "Grand Jersey", "Laurel Saddlewood"):
        f_ = max(f_, 0.75) if v_["status"] != "assemble_same" else 1.0   # plan block counts already assume assembly
    if f_ < 0.999:
        for key in ("gap", "gap_hist", "gap_bonus", "rz_upside"):
            if m.get(key): m[key] = round(m[key] * f_)
    partners = ", ".join(v_["partners"][:3]) + (" and others" if v_["n_partners"] > 3 else "")
    note = f"; {VIA_NOTE[v_['status']]}" + (f" ({partners})" if partners else "") + (f": value x{f_:g}" if f_ < 0.999 else "")
    m["cap_basis"] = (m.get("cap_basis") or "") + note
    if m.get("rz_basis"): m["rz_basis"] += note
    m["viability"] = v_["status"]; n_via[v_["status"]] += 1
# Journal Square lots valued at the height of an assembled block (apply_plans): the assembly itself is uncertain, so
# lots the geometry screen didn't already discount for assembly take the same x0.75 (holdouts, assembly cost).
for m in model:
    if "could be assembled with" in (m.get("cap_basis") or "") and m.get("viability") not in ("assemble_mixed", "assemble_same", "not_viable"):
        for key in ("gap", "gap_hist", "gap_bonus", "rz_upside"):
            if m.get(key): m[key] = round(m[key] * 0.75)
        m["cap_basis"] += ": value x0.75 for the assembly"
        n_via["jsq assembly"] += 1
print("viability", dict(n_via))
# ---- literal bulk rules in historic districts (Oct 2026 audit; zoning only, not Historic Preservation Commission review)
# The four downtown districts are zoned H: 4 stories and 40 ft, 80% lot coverage, 30 ft rear yard, 1,800 sf minimum
# lot (LDO 345-58, as cited in the Z20-046 staff report). West Bergen-East Lincoln Park keeps its base zones (RH-1:
# 3 stories, 4,000 sf minimum lot; RH-2: 3 stories, 2,500 sf minimum lot; R-3: 4 stories, or 8 on 6,000 sf+).
#  - A lot under its zone's minimum size that can't be combined with neighbours needs a variance: not counted.
#  - A building already at the zone's height limit has no room to grow: not counted.
#  - With the historic cap on, a building already at the capped height has no room to grow under the cap either: its
#    capped gap is zero (otherwise the gap is the value of tearing down and rebuilding at the same height).
H_MINLOT = {"H": 1800, "RH-1": 4000, "RH-2": 2500}
def _lit_max(z, a):
    return {"H": 4, "RH-1": 3, "RH-2": 3, "R-1": 3, "R-3": 8 if a >= 6000 else 4, "NC-1": 5}.get(z)
def _desc_st(d):
    f_ = re.findall(r"(\d+(?:\.5)?)\s*S", d or "")
    return max(float(x) for x in f_) if f_ else None
n_lit = collections.Counter()
for m in model:
    if not m.get("historic") or m["category"] == "built out / recent" or not (m.get("gap") or m.get("gap_hist") or m.get("gap_bonus")):
        continue
    z_, a_ = m["zone"], m.get("area_sqft") or 0
    if z_ == "H" and str(m["block"]) in ("14301", "14302"): z_ = "NC-3"   # Paulus Hook north of York St follows NC-3 (345-58B)
    st_ = m.get("stories") if (m.get("stories") or 0) > 0 else _desc_st(m.get("bldg_desc"))
    lm_ = _lit_max(z_, a_)
    via_ = (VIA.get(f'{m["block"]}-{m["lot"]}') or {}).get("status")
    why = None
    if z_ in H_MINLOT and a_ < H_MINLOT[z_] and via_ not in ("assemble_same", "assemble_mixed"):
        why = f"under the {z_} zone's {H_MINLOT[z_]:,} sf minimum lot size and can't be combined with neighbours: needs a variance"
    elif lm_ and st_ and st_ >= lm_:
        why = f"already at the {z_} zone's {lm_}-story height limit"
    if why:
        for key in ("gap", "gap_hist", "gap_bonus"):
            m[key] = 0
        m["cap_basis"] = (m.get("cap_basis") or "") + "; " + why + ": not counted"
        n_lit["not buildable as of right"] += 1
    elif st_ and m.get("cap_stories_hist") and st_ >= m["cap_stories_hist"] and m.get("gap_hist"):
        m["gap_hist"] = 0
        m["cap_basis"] = (m.get("cap_basis") or "") + f"; already at the historic-cap height ({m['cap_stories_hist']:g} stories): no capped gap"
        n_lit["at historic cap"] += 1
print("historic literal rules", dict(n_lit))
# ---- redevelopment-plan minimum lot sizes (Oct 2026 audit, after the Harborside pier-tip lot 11603-10). A lot under its
# plan district's minimum counts only if it adjoins other open or underbuilt lots in the same plan that together reach
# the minimum; otherwise it can't be built as of right. Districts with "existing lots of record conform" or a fallback
# to another district's rules are left out (Morris Canal TOD South falls back to Residential, not to nothing).
PLAN_MINLOT = {
    ("Exchange Place North", None): (43560, "Exchange Place North plan: 1-acre minimum lot in every district"),
    ("Colgate", "Mixed Use"): (30000, "Colgate plan, Mixed-Use District: 30,000 sf minimum lot"),
    ("Colgate", "Esplanade District"): (30000, "Colgate plan, Esplanade District: 30,000 sf minimum lot"),
    ("Powerhouse", "Transition Zone"): (15000, "Powerhouse Arts District plan, Transition Zone: 15,000 sf minimum lot"),
    ("Powerhouse", "Highrise Zone"): (29500, "Powerhouse Arts District plan, High Rise Zone: 29,500 sf minimum lot"),
    ("Powerhouse", "Southern Edge Transition Zone"): (10000, "Powerhouse Arts District plan, Southern Edge Transition Zone: 10,000 sf minimum lot"),
    ("Montgomery Gateway", "Residential New Construction"): (10000, "Montgomery Gateway plan, Residential New Construction District: 10,000 sf minimum lot"),
    ("Montgomery Gateway", "Community Commercial"): (10000, "Montgomery Gateway plan, Community Commercial District: 10,000 sf minimum lot"),
}
def _minlot(m):
    return PLAN_MINLOT.get((m["zone"], m.get("district"))) or PLAN_MINLOT.get((m["zone"], None))
def _rings(g):
    if not g: return []
    return [p[0] for p in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"])]
def _near(g1, g2, tol=2.0):
    # any vertex of one polygon within tol metres of an edge of the other
    import math
    k_ = 111320 * math.cos(math.radians(40.72))
    A = [[(x * k_, y * 110540) for x, y in r] for r in _rings(g1)]
    B = [[(x * k_, y * 110540) for x, y in r] for r in _rings(g2)]
    def seg_d(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]; L2 = dx * dx + dy * dy
        t = 0 if not L2 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
        return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
    for P, Q in ((A, B), (B, A)):
        for r in P:
            for p in r:
                for q in Q:
                    if any(seg_d(p, q[i], q[i + 1]) <= tol for i in range(len(q) - 1)):
                        return True
    return False
def _bbox(g):
    xs = [x for r in _rings(g) for x, _ in r]; ys = [y for r in _rings(g) for _, y in r]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None
_open = lambda m: m["category"] in ("vacant / parking", "underbuilt") and (m.get("gap") or m.get("gap_hist"))
# partners: open lots that aren't apartment buildings of 20+ homes or additions-only towers (judged before this rule runs,
# so the result doesn't depend on lot order); survey areas are approximate, so a group within 5% of the minimum counts
_partner = {(o["block"], o["lot"]) for o in model if _open(o) and (o.get("units") or 0) < 20 and "additions only" not in (o.get("cap_basis") or "")
            and "only the plan's 4-story additions" not in (o.get("cap_basis") or "")}
n_min = collections.Counter()
for m in model:
    ml_ = _minlot(m)
    if not ml_ or (m["block"], m["lot"]) not in _partner and not _open(m) or m.get("approved") or m.get("homes_est") or (m.get("area_sqft") or 0) >= ml_[0]:
        continue
    # grow the group of adjoining open lots in the same plan
    grp, todo, seen = [m], [m], {(m["block"], m["lot"])}
    peers = [o for o in model if o["zone"] == m["zone"] and (o["block"], o["lot"]) in _partner and (o["block"], o["lot"]) not in seen]
    while todo and sum(o.get("area_sqft") or 0 for o in grp) < 0.95 * ml_[0]:
        cur = todo.pop(); gb = _geomap.get((cur["block"], cur["lot"])); bb = _bbox(gb)
        for o in peers:
            k2 = (o["block"], o["lot"])
            if k2 in seen: continue
            ob = _bbox(_geomap.get(k2))
            if not bb or not ob or ob[0] > bb[2] + 3e-5 or ob[2] < bb[0] - 3e-5 or ob[1] > bb[3] + 3e-5 or ob[3] < bb[1] - 3e-5:
                continue
            if _near(gb, _geomap.get(k2)):
                seen.add(k2); grp.append(o); todo.append(o)
    tot_ = sum(o.get("area_sqft") or 0 for o in grp)
    if tot_ >= 0.95 * ml_[0]:
        m["cap_basis"] = (m.get("cap_basis") or "") + f"; under the plan's {ml_[0]:,} sf minimum lot ({ml_[1]}): counts only combined with adjoining open lots ({tot_:,.0f} sf together)"
        n_min["kept, combinable"] += 1
    else:
        _zero(m, f"{m.get('area_sqft') or 0:,.0f} sf, under the {ml_[1]}" + (f"; with adjoining open lots only {tot_:,.0f} sf" if len(grp) > 1 else "; no adjoining open lots to combine with") + ": not buildable as of right", rz_too=True)
        n_min["under minimum lot"] += 1
        print("  minlot zero", m["block"], m["lot"], m.get("addr"), round(m.get("area_sqft") or 0), round(tot_))
print("plan minimum lot sizes", dict(n_min))
# ---- Newport Residential District density transfer (Oct 2026, user). The plan caps density at 200 homes per acre of
# developable area but lets "individual development projects ... exceed this limit provided that the overall density limit
# for the entire district is not exceeded" (Sec. VI.C.1.c(1)); FAR 10 is likewise an overall district figure, and the plan
# sets no height limit. Homes the district can still take but no remaining lot uses (Newport Green, Piers 200 and 202 and
# other land that can't be built) move to the remaining open, unapproved vacant / parking lots, by lot area, up to the
# density of the densest approved Newport project (44 Park Lane North: 355 homes on 1.45 acres, ~245 homes/acre).
NP_LEFT = 3727            # district limit (200/acre x 90% of 49.1 acres = 8,831) less 5,105 homes built (apply_plans pool)
NP_CAP_HPA = 245
_np_res = [m for m in model if m["zone"] == "Newport" and m.get("district") in ("Residential Northern", "Residential Southern")]
def _np_homes(m):
    if m.get("approved") and m.get("homes_est"): return m["homes_est"]
    return (m.get("potential_hist") or 0) / m["rate"] if (m.get("rate") or 0) > 100 else 0
_np_used = sum(_np_homes(m) for m in _np_res if (m.get("gap") or m.get("approved")) and not m["excluded_public"])
_np_elig = [m for m in _np_res if m["category"] == "vacant / parking" and m.get("gap") and not m.get("approved")
            and not m["excluded_public"] and (m.get("rate") or 0) > 100]
_np_room = {id(m): max(0.0, NP_CAP_HPA * m["area_sqft"] / 43560 - _np_homes(m)) for m in _np_elig}
_np_spare = max(0.0, NP_LEFT - _np_used); _np_f = min(1.0, _np_spare / (sum(_np_room.values()) or 1))
for m in _np_elig:
    add_ = _np_room[id(m)] * _np_f
    if add_ < 1: continue
    h0_ = _np_homes(m); r_ = (h0_ + add_) / h0_
    gratio_ = m["gap"] / max(1, m["potential_hist"] - m["billed"])
    for key in ("potential", "potential_hist", "potential_bonus"):
        if m.get(key): m[key] = round(m[key] * r_)
    for key, pk in (("gap", "potential"), ("gap_hist", "potential_hist"), ("gap_bonus", "potential_bonus")):
        if m.get(key): m[key] = round(max(0, (m[pk] - m["billed"]) * gratio_))
    m["cap_basis"] = (m.get("cap_basis") or "") + (f"; Newport density transfer: the district has room for about {_np_spare:,.0f} more homes than its remaining "
        f"lots use (the plan lets projects exceed 200/acre within the district total), so this lot is counted at about {h0_ + add_:,.0f} homes "
        f"({(h0_ + add_) / (m['area_sqft'] / 43560):,.0f}/acre, up to the 245/acre of the densest approved Newport project)")
    print("  newport transfer", m["block"], m["lot"], m.get("addr"), round(h0_), "->", round(h0_ + add_))
print("newport density transfer: spare", round(_np_spare), "used", round(_np_used))
# Approved additions on an occupied lot (user, Oct 2026): 593 Montgomery St, an 18-story, 98-home tower with medical
# offices on the parking lot that wraps Jones Hall (lot 13601-1, 591 Montgomery), approved by the zoning board June
# 2025, not started. Jones Hall stays; only the new homes count, at the lot's per-new-home rate ($5,253).
APPROVED_ADDITIONS = {("13601", "1"): (98, 5253, "593 Montgomery St: 18-story, 98-home tower approved June 2025 on the parking lot around Jones Hall (not started); Jones Hall stays")}
for m in model:
    ad_ = APPROVED_ADDITIONS.get((m["block"], m["lot"]))
    if not ad_:
        continue
    add_ = round(ad_[0] * ad_[1])
    m["potential"] = m["potential_hist"] = m["potential_bonus"] = round(m["billed"] + add_)
    m["gap"] = m["gap_hist"] = m["gap_bonus"] = add_
    m["rz_upside"] = 0; m["category"] = "underbuilt"; m["realization"] = 1.0; m["homes_est"] = ad_[0]
    m["cap_basis"] = f"{ad_[2]}: {ad_[0]} homes x ${ad_[1]:,} per new home"
WHOLE_BLOCK_PLANS = {"Laurel Saddlewood"}   # plans whose capacity requires assembling a whole block of homes
# ---- realization of occupied buildings (Oct 2026) --------------------------------------------------------------
# Full build-out assumes every underbuilt lot is rebuilt. Occupied buildings are less likely to be torn down than vacant
# land or parking, and the more the building is worth relative to its land, the less likely. Shares use the improvement-
# to-land assessed value ratio (I/L) from the 2026 MOD IV tax list:
#  - non-residential buildings: I/L under 0.5 x1.0 (land is most of the value: classic soft site), 0.5-1 x0.75,
#    1-2 x0.5, 2-4 x0.35, over 4 x0.25.
#  - occupied homes and small apartment buildings: I/L under 0.5 x0.7, 0.5-1 x0.45, 1-2 x0.3, over 2 x0.15. These average
#    about 35% across the 2,600 underbuilt 1-4 family lots, matching the turnover estimate (since 2015 about 57 small-lot
#    buildings a year against ~22,700 older small homes; assuming half replaced homes, ~850 of them in 30 years).
#  Lots missing from the MOD IV file fall back to the earlier rule (homes 35%; non-residential by height).
COMM_TIERS = [(0.5, 1.0), (1.0, 0.75), (2.0, 0.5), (4.0, 0.35), (1e9, 0.25)]
HOME_TIERS = [(0.5, 0.7), (1.0, 0.45), (2.0, 0.3), (1e9, 0.15)]
HOME_SHARE = 0.35
COMM_SHARE = {1: 1.0, 2: 0.6, 3: 0.6}; COMM_SHARE_TALL = 0.35
def _tier(tiers, x):
    for lim, f in tiers:
        if x < lim: return f
n_real = collections.Counter()
for m in model:
    if m["zone"] in WHOLE_BLOCK_PLANS:
        # the plan only works if the whole block sells together: the assembly discount (viability) already covers
        # the chance that owners don't all sell, so the one-owner teardown share isn't applied on top (user, Oct 2026)
        continue
    if m["category"] != "underbuilt" or m.get("realization") is not None:
        continue
    k_ = f'{m["block"]}-{m["lot"]}'
    if k_ in LEASED or (m.get("pilot_assumed") and m["zone"] in ("Canal Crossing", "Bayfront I")) or (m["block"], m["lot"]) in AUDIT_KEEP \
            or (m["block"], m["lot"]) == ("11603", "20") \
            or (m["block"], m["lot"]) in CLOSED_HOSPITALS:   # 1 Harborside Place: additions only; closed hospitals stand empty
        continue
    u_, s_ = m.get("units") or 0, m.get("stories") or 0
    md = MODIV.get(k_)
    il = (md[1] / md[0]) if md and md[0] > 0 else None
    if u_ >= 1:
        kind = "occupied 1-4 family home" if u_ <= 4 else "occupied apartment building"
        f_ = _tier(HOME_TIERS, il) if il is not None else HOME_SHARE
    elif s_ >= 1 or (il is not None and md[1] > 0):
        kind = "occupied non-residential building"
        f_ = _tier(COMM_TIERS, il) if il is not None else COMM_SHARE.get(int(round(s_)), COMM_SHARE_TALL if s_ >= 4 else 1.0)
    else:
        continue
    m["il_ratio"] = round(il, 2) if il is not None else None
    if f_ >= 0.999:
        continue
    for key in ("gap", "gap_hist", "gap_bonus", "rz_upside"):
        if m.get(key): m[key] = round(m[key] * f_)
    why = f"{kind}" + (f", building worth {il:.1f}x its land" if il is not None else "")
    note = f"; {why}: counted at {f_:.0%} (occupied buildings are less likely to be redeveloped)"
    m["cap_basis"] = (m.get("cap_basis") or "") + note
    if m.get("rz_basis"): m["rz_basis"] += note
    m["realization"] = f_; n_real[kind] += 1
print("realization shares", dict(n_real))
# Large retail under 20+ year leases (user): kept, but its future tax is discounted to today's value.
# Redevelopment assumed to start after LEASE_YEARS; factor = 1 / (1 + DISCOUNT_RATE) ** LEASE_YEARS (4% over 20 years = 0.46).
LEASE_YEARS, DISCOUNT_RATE = 20, 0.04
LEASE_FACTOR = round(1 / (1 + DISCOUNT_RATE) ** LEASE_YEARS, 3)
for m in model:
    if f'{m["block"]}-{m["lot"]}' in LEASED and not m.get("lease_discounted"):
        for key in ("gap", "gap_hist", "gap_bonus", "rz_upside"):
            if m.get(key):
                m[key] = round(m[key] * LEASE_FACTOR)
        note = f"; retail under 20+ year leases: value discounted x{LEASE_FACTOR} ({LEASE_YEARS} years at {DISCOUNT_RATE:.0%})"
        m["cap_basis"] = (m.get("cap_basis") or "") + note
        if m.get("rz_basis"): m["rz_basis"] += note
        m["lease_discounted"] = True
# Piers and underwater lots (user feedback: very hard to build on). Existing piers: marine structural work,
# NJDEP waterfront permits and smaller buildable footprints -> half value. Underwater lots with no pier would need
# new over-water construction, which is rarely permitted -> a quarter of value.
PIER = re.compile(r"PIER|DOCK", re.I); UNDERWATER = re.compile(r"UNDERWATER|U/W LOT", re.I)
for m in model:
    if m.get("water_discounted") or m.get("no_water_discount"):
        continue
    d_, o_ = m.get("bldg_desc") or "", m.get("owner") or ""
    f_ = 0.25 if UNDERWATER.search(d_) else (0.5 if (PIER.search(d_) or re.search(r"\bPIER\b.*(L\.?L\.?C|INC|ASSOC|CORP)", o_)) and not re.search(r"LOADING", d_) else None)
    if f_ is None:
        continue
    for key in ("gap", "gap_hist", "gap_bonus", "rz_upside"):
        if m.get(key):
            m[key] = round(m[key] * f_)
    note = (f"; {'underwater lot' if f_ == 0.25 else 'pier'}: value x{f_} (building over water is costly and tightly permitted)")
    m["cap_basis"] = (m.get("cap_basis") or "") + note
    if m.get("rz_basis"): m["rz_basis"] += note
    m["water_discounted"] = f_
# Palisades cliff and Palisades Preservation Overlay (user feedback; proxy from cliff.py until the PPOD map is added)
CLIFF = json.load(open("cliff_lots.json")) if os.path.exists("cliff_lots.json") else {}
for m in model:
    c_ = CLIFF.get(f'{m["block"]}-{m["lot"]}')
    if not c_ or m.get("cliff_discounted") or m.get("approved"):   # approved projects already met the overlay's rules
        continue
    f_ = c_[3]
    # The PPOD (LDO 345-60.1) bars building on grades over 30% (and within 10 ft of them) and sets building lines 30 ft
    # back from the cliff edge at the top and 65 ft back at the base. A vacant lot on the face that is a long strip
    # (compactness under 0.4) and narrower on average than those two setbacks combined (95 ft) is the slope itself.
    if (c_[1] > 0 and f_ <= 0.5 and c_[2] < 0.4 and m["category"] == "vacant / parking"
            and 0 < _avg_width(_geomap.get((m["block"], m["lot"]))) < 95 and not m.get("approved")):
        _zero(m, f"Palisades cliff slope: a strip about {_avg_width(_geomap.get((m['block'], m['lot']))):.0f} ft wide on average on the cliff face; the Palisades Preservation Overlay bars building on grades over 30% and sets building lines 30 ft from the cliff top and 65 ft from its base, which leaves no buildable land", rz_too=True)
        m["cliff_discounted"] = 0; print("  cliff slope zero", m["block"], m["lot"], m.get("addr"))
        continue
    for key in ("gap", "gap_hist", "gap_bonus", "rz_upside"):
        if m.get(key):
            m[key] = round(m[key] * f_)
    note = f"; Palisades: {c_[4]}: value x{f_}"
    m["cap_basis"] = (m.get("cap_basis") or "") + note
    if m.get("rz_basis"): m["rz_basis"] += note
    m["cliff_discounted"] = f_
# ---- land banking / phased build-out (Oct 2026) ------------------------------------------------------------------
# Large holdings are built a phase at a time. Each holding in land_bank.json is scheduled at its area's historical pace,
# best sites first, and each lot's value is discounted at 4% a year to when it would start (plus half its own build time),
# the same rate as the lease discount. Leased retail is skipped (already delayed 20 years).
LB = json.load(open("land_bank.json"))
MAIL_KEYS = json.load(open("core/out/mailing_keys.json"))   # lot -> [building key, full key] (core/mailing.py)
_hist = collections.defaultdict(float)
for m in model:
    if 2010 <= (m.get("yr_built") or 0) <= 2025 and (m.get("units") or 0) >= 50:
        _hist[m["zone"]] += m["units"]
PACE = {z: v / 16 for z, v in _hist.items()}
LB_RATE = 0.04
n_lb = collections.Counter()
def _homes(m, pot):
    r_ = m.get("rate") or 0
    return pot / (r_ if r_ > 100 else 9000.0)
for h in LB["holders"]:
    pace = h.get("pace") or PACE.get(h.get("pace_zone"))
    if not pace:
        continue
    own_re = re.compile(h["owner"], re.I) if h.get("owner") else None
    mail_keys = set(h.get("mail_keys") or [])
    not_re = re.compile(h["not_owner"], re.I) if h.get("not_owner") else None
    first = set(h.get("first_lots", []))
    def _match(m):
        if h.get("zones") and m["zone"] not in h["zones"]: return False
        if own_re is None and not mail_keys: return True
        mk_ = MAIL_KEYS.get(f'{m["block"]}-{m["lot"]}')
        return bool((own_re and own_re.search(m.get("owner") or "")) or (mk_ and mk_[0] in mail_keys))
    lots_ = [m for m in model if _match(m) and not m["excluded_public"] and not m.get("landbank")
             and not (not_re and not_re.search(m.get("owner") or ""))
             and f'{m["block"]}-{m["lot"]}' not in LEASED
             and ((m["category"] != "built out / recent" and (m.get("gap_hist") or 0) > 0) or (m.get("rz_upside") or 0) > 0)]
    order = sorted(lots_, key=lambda m: (f'{m["block"]}-{m["lot"]}' not in first, m["category"] != "vacant / parking",
                                         -((m.get("gap_hist") or 0) + (m.get("rz_upside") or 0)) / max(m["area_sqft"], 1)))
    uniform = h.get("uniform")
    for view in ("cur", "rz"):
        t = 0.0
        if uniform:
            # phased master plan on one landowner's land: the order of lots is unknown, so every lot not already
            # approved gets the program-wide average discount (build the remaining homes evenly at the pace)
            hs = 0.0
            for m in order:
                if f'{m["block"]}-{m["lot"]}' in first: continue
                if view == "cur" and (m["category"] == "built out / recent" or not m.get("gap_hist")): continue
                if view == "rz" and not m.get("rz_upside"): continue
                hs += (m.get("homes_est") or _homes(m, m["potential_hist"])) if view == "cur" else _homes(m, max(m.get("rz_potential") or 0, m["potential_hist"]))
            D = hs / pace
            uni_f = round((1 - (1 + LB_RATE) ** -D) / (D * math.log(1 + LB_RATE)), 3) if D > 0 else 1.0
        for m in order:
            k_ = f'{m["block"]}-{m["lot"]}'
            if view == "cur":
                if m["category"] == "built out / recent" or not m.get("gap_hist"):
                    continue
                hm = m.get("homes_est") or _homes(m, m["potential_hist"])
            else:
                if not m.get("rz_upside"):
                    continue
                hm = _homes(m, max(m.get("rz_potential") or 0, m["potential_hist"]))
            dur = hm / pace
            start = 0.0 if k_ in first else t
            f_ = round(1 / (1 + LB_RATE) ** (start + dur / 2), 3)
            if uniform and k_ not in first:
                f_ = uni_f
            if k_ not in first:
                t += dur
            keys = ("gap", "gap_hist", "gap_bonus") if view == "cur" else ("rz_upside",)
            for key in keys:
                if m.get(key): m[key] = round(m[key] * f_)
            note = (f"; phased build-out ({h['name']}, about {pace:,.0f} homes a year, " + (h.get("pace_note") or "the area's 2010-2025 pace") + "): " +
                    (f"remaining {D:.0f} years of building spread evenly, value x{f_}" if uniform and k_ not in first
                     else f"starts in about {start:.0f} years, value x{f_}"))
            if view == "cur":
                m["cap_basis"] = (m.get("cap_basis") or "") + note; m["landbank_cur"] = f_
            else:
                m["rz_basis"] = (m.get("rz_basis") or "") + note; m["landbank_rz"] = f_
            m["landbank"] = h["name"]
            n_lb[(h["name"], view)] += 1
    n_lb[(h["name"], "pace")] = round(pace)
print("land banking", dict(n_lb))
# ---- very large single sites: built a tower at a time (Oct 2026) ---------------------------------------------------
# A site holding more than ~700 homes is really several towers. Each is assumed to be ~450 homes, one starting every
# 3 years, and each tower's value is discounted at 4% a year to its start (the first starts now). Rezoning homes come
# after the current-zoning towers. Holdings already phased, leased retail and known PILOT deals are skipped.
BIG_SITE, TOWER_HOMES, TOWER_GAP_YRS = 700, 450, 3
def _tower_factor(first_home, homes):
    if homes <= 0: return 1.0
    i0 = int(first_home // TOWER_HOMES); i1 = int(math.ceil((first_home + homes) / TOWER_HOMES))
    fs, ws = 0.0, 0.0
    for i in range(i0, i1):
        lo, hi = max(first_home, i * TOWER_HOMES), min(first_home + homes, (i + 1) * TOWER_HOMES)
        w = max(0.0, hi - lo); fs += w / (1 + LB_RATE) ** (TOWER_GAP_YRS * i); ws += w
    return round(fs / ws, 3) if ws else 1.0
n_big = collections.Counter()
for m in model:
    k_ = f'{m["block"]}-{m["lot"]}'
    if m.get("landbank") or k_ in LEASED or (m.get("pilot_assumed") and m["zone"] in ("Canal Crossing", "Bayfront I")) or m["excluded_public"]:
        continue
    h_cur = (m.get("homes_est") or _homes(m, m["potential_hist"])) if (m["category"] != "built out / recent" and (m.get("gap_hist") or 0) > 0) else 0.0
    h_all = _homes(m, max(m.get("rz_potential") or 0, m["potential_hist"])) if m.get("rz_upside") else h_cur
    if max(h_cur, h_all) <= BIG_SITE:
        continue
    notes = []
    if h_cur > BIG_SITE:
        f_ = _tower_factor(0, h_cur)
        for key in ("gap", "gap_hist", "gap_bonus"):
            if m.get(key): m[key] = round(m[key] * f_)
        m["cap_basis"] = (m.get("cap_basis") or "") + (f"; very large site (~{h_cur:,.0f} homes): built a ~{TOWER_HOMES}-home tower every "
                                                       f"{TOWER_GAP_YRS} years, value x{f_}")
        m["bigsite_cur"] = f_; n_big["cur"] += 1
    if m.get("rz_upside") and h_all > BIG_SITE:
        f_r = _tower_factor(h_cur, max(0.0, h_all - h_cur))
        m["rz_upside"] = round(m["rz_upside"] * f_r)
        if m.get("rz_basis"): m["rz_basis"] += (f"; very large site (~{h_all:,.0f} homes with rezoning): the added homes come after "
                                                f"the current-zoning towers, value x{f_r}")
        m["bigsite_rz"] = f_r; n_big["rz"] += 1
print("very large sites phased", dict(n_big))

# ---- downtown demand limit (Oct 2026; user: only north of the Turnpike extension) ----------------------------------
# Downtown north of the NJ Turnpike Extension can only absorb so many new homes a year. 2020-2025 it delivered about
# 4,600 homes in buildings of 20+ (about 760 a year, its strongest stretch). All current-zoning capacity there is
# spread evenly at that pace and every lot gets the same average discount (4% a year), replacing the owner / big-site
# phasing for those lots. Occupied lots count at their realization share of homes. Rezoning upside is left as capacity.
# Dec 22, 2026 (user): raised in proportion to the citywide cap on homes finished a year, 3,200 to 5,100 (middle scenario).
DT_PACE = 1211
DT_SOUTH = {"Liberty Harbor North", "Grand Jersey", "Liberty Harbor", "Tidewater", "Morris Canal", "Canal Crossing",
            "Bayfront I", "Journal Square 2060"}
def in_downtown(m):
    lon, lat = m.get("lon"), m.get("lat")
    return (lon is not None and lon >= -74.0625 and 40.7135 <= lat <= 40.74 and m["zone"] not in DT_SOUTH
            and m.get("hood") != "Journal Square")
dt = [m for m in model if in_downtown(m) and m["category"] != "built out / recent" and (m.get("gap_hist") or 0) > 0
      and not m["excluded_public"] and f'{m["block"]}-{m["lot"]}' not in LEASED]
dt_homes = sum((m.get("homes_est") or _homes(m, m["potential_hist"])) * (m.get("realization") or 1.0) for m in dt)
D_dt = dt_homes / DT_PACE
DT_F = round((1 - (1 + LB_RATE) ** -D_dt) / (D_dt * math.log(1 + LB_RATE)), 3) if D_dt > 0 else 1.0
for m in dt:
    prior = (m.get("landbank_cur") or 1.0) * (m.get("bigsite_cur") or 1.0)
    for key in ("gap", "gap_hist", "gap_bonus"):
        if m.get(key): m[key] = round(m[key] / prior * DT_F)
    m["cap_basis"] = (m.get("cap_basis") or "") + (f"; downtown demand limit: about {dt_homes:,.0f} homes of capacity north of the "
                                                   f"Turnpike Extension at ~{DT_PACE:,} a year take {D_dt:.0f} years; "
                                                   f"value x{DT_F} (replaces owner / site phasing)")
    m["downtown_f"] = DT_F
print("downtown demand limit: lots", len(dt), "homes", round(dt_homes), "years", round(D_dt, 1), "factor", DT_F)

sites = [m for m in model if (m["category"] != "built out / recent" or (m.get("rz_upside") or 0) > 0) and not m["excluded_public"]]
CATS = ["vacant / parking", "underbuilt", "built out / recent"]
zones = sorted({m["zone"] for m in sites})
# Neighborhood names shown on the map: the same lot-by-lot names as the revaluation map (user's neighborhood file and
# names, Oct 2026: Paulus Hook, Lackawanna, Hilltop, County Plaza, West Bergen, Greenville, Riverview, Croxton,
# Jackson Hill North / South, Country Village with Our Lady of Mercy, etc.). Display only: the model's neighborhood rates keep the city field's areas.
_LH = json.load(open("core/out/lot_hood.json")) if os.path.exists("core/out/lot_hood.json") else {}
_HR = json.load(open("core/out/hood_rename.json")) if os.path.exists("core/out/hood_rename.json") else {}
def _hood_name(m):
    return _LH.get(f'{m["block"]}-{m["lot"]}') or _HR.get(m["hood"] or "", m["hood"] or "")
hoods = sorted({_hood_name(m) for m in sites})
hists = sorted({m["historic"] for m in sites if m["historic"]})

rows = []
for m in sites:
    g = geo.get((m["block"], m["lot"]))
    if not g:
        continue
    rows.append([
        geom_q(g),
        m["block"], m["lot"], m["addr"] or "", CONDO_LABEL.capitalize() if f'{m["block"]}-{m["lot"]}' in CONDO_SEP else owner_page(m["owner"]), m["bldg_desc"] or "",
        hoods.index(_hood_name(m)), zones.index(m["zone"]), 1 if m["redev"] else 0,
        hists.index(m["historic"]) + 1 if m["historic"] else 0,
        round(m["area_sqft"]), round(m["billed"]), m["stories"] if m["stories"] is not None else -1,
        m["cap_stories"], m["cap_stories_hist"],
        m["potential"], m["potential_hist"], m["gap"], m["gap_hist"],
        CATS.index(m["category"]), 1 if ((m["public_owner"] or m["exempt_now"]) and not JCRA.search(m.get("owner") or "")
                                         and f'{m["block"]}-{m["lot"]}' not in SHOW_PUBLIC) else 0,
        m["yr_built"] or 0,
        m["cap_basis"] if (m.get("cap_basis") or "").startswith("From the plan") else "",
        m.get("district") or "", 1 if m.get("no_housing") else 0, m.get("cap_far"), 1 if m.get("senior_only") else 0,
        m.get("potential_bonus", m["potential_hist"]), m.get("gap_bonus", m["gap_hist"]), m.get("bonus_note") or "",
        m.get("rz_upside") or 0, m.get("rz_potential") or 0, m.get("rz_basis") or "", m.get("rz_dist_m") or 0, m.get("rz_station") or "",
        1 if m.get("rz_featured") else 0,
        lot_ward(m),
        1 if JCRA.search(m.get("owner") or "") else (SHOW_KIND.get(f'{m["block"]}-{m["lot"]}', 0)),
        1 if f'{m["block"]}-{m["lot"]}' in LEASED else 0,
    ])

zone_links = {}
for f in zon:
    p = f["properties"]
    zone_links.setdefault(p["ZONE"], p["LINK"])

outlines = {
    "zoning": [[geom_q(f["geometry"]), f["properties"]["ZONE"], 1 if f["properties"]["REPLAN"] == "Yes" else 0]
               for f in zon if f.get("geometry")],
    "historic": [[geom_q(f["geometry"]), f["properties"]["Name"]] for f in his],
    "wards": [[[[ring_q([(r[i] / 1e5 - 74.12, r[i + 1] / 1e5 + 40.68) for i in range(0, len(r), 2)])]
                  for r in w["rings"]], w["name"]] for w in json.load(open("core/out/shapes.json"))["wards"]],
}

params = json.load(open("model_params.json"))
all_m = model
summary = {
    "lots_total": len(lots),
    "modeled": len(model),
    "excluded": params["excluded"],
    "billed_total": round(sum(f["properties"]["billed"] for f in lots)),
    "city_rate": params["city_rate"], "unit_tax": params.get("per_unit_city"),
}

data = {
    "origin": [LON0, LAT0, Q], "zones": zones, "hoods": hoods, "hists": hists, "cats": CATS,
    "zone_links": {z: zone_links.get(z) for z in zones}, "sites": rows, "outlines": outlines,
    "summary": summary,
}
s = json.dumps(data, separators=(",", ":"))
open("page_data.json", "w").write(s)
print("sites", len(rows), "dup keys", dups, "bytes", len(s))

# flags matching the page's filters
for m in model:
    key_ = f'{m["block"]}-{m["lot"]}'
    m["public_hidden"] = bool((m["public_owner"] or m["exempt_now"]) and not JCRA.search(m.get("owner") or "") and key_ not in SHOW_PUBLIC)
    m["always_shown"] = "Redevelopment agency land" if JCRA.search(m.get("owner") or "") else (
        "NJ Transit land" if SHOW_KIND.get(key_) == 2 else ("Public land, always shown" if key_ in SHOW_PUBLIC else ""))
    m["leased_retail"] = key_ in LEASED
    m["izo_tier"] = None
    mt = re.search(r"inclusionary Tier (\d)", m.get("rz_basis") or "")
    if mt: m["izo_tier"] = int(mt.group(1))
# tax status from the shared building register (core/out/buildings.csv): the same status the revaluation and
# rent-control models use (taxable, pilot, mixed, abated-5yr, abated-affordable, abated-likely, exempt)
_REG = {r_["block_lot"]: r_ for r_ in csv.DictReader(open("core/out/buildings.csv"))} if os.path.exists("core/out/buildings.csv") else {}
for m in model:
    r_ = _REG.get(f"{m['block']}-{m['lot']}") or {}
    m["tax_status"], m["tax_status_reason"] = r_.get("status", ""), r_.get("status_reason", "")
# full CSV of every modeled lot
cols = ["block", "lot", "addr", "owner", "bldg_desc", "hood", "ward", "ward_map", "zone", "zone_name", "redev", "historic",
        "category", "vacant", "public_owner", "exempt_now", "abated_likely", "area_sqft", "billed", "stories",
        "units", "yr_built", "district", "no_housing", "senior_only", "cap_stories", "cap_stories_hist", "cap_far", "cap_basis", "rate", "rate_basis",
        "potential", "potential_hist", "gap", "gap_hist", "potential_bonus", "gap_bonus", "bonus_note", "adu_sqft", "adu_tax", "rz_potential", "rz_upside", "rz_basis", "rz_station", "rz_dist_m", "rz_public", "rz_featured", "rz_vacant", "excluded_public", "public_hidden", "always_shown", "leased_retail", "water_discounted", "cliff_discounted", "viability", "realization", "il_ratio", "landbank", "landbank_cur", "landbank_rz", "bigsite_cur", "bigsite_rz", "downtown_f", "izo_tier", "pilot_assumed", "homes_est", "zone_link", "lon", "lat", "tax_status", "tax_status_reason"]
with open("jc_tax_potential_lots.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for m in sorted(model, key=lambda m: -m["gap_hist"]):
        w.writerow(m)
print("csv rows", len(model))
