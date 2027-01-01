"""Permanent exclusions for public land (user): anything tied to a train station or rail right-of-way, and city facilities."""
import re, json
_FP = json.load(open("featured_public.json"))
FEATURED = {k for g, v in _FP.items() if not g.startswith("_") for k in v}
RAIL_OWNER = re.compile(r"CONRAIL|CONSOLIDATED R|PORT AUTH|NORFOLK|CSX|RAILROAD|RAILWAY|N\.?\s?J\.?\s*TRANSIT|NEW JERSEY TRANSIT|TRANS-HUDSON", re.I)
RAIL_DESC = re.compile(r"\bRR\b|RAIL|R\.O\.W|\bROW\b|TRACK|MAIN STEM|CLASS II|2ND CLASS|TRANS\.? CENTER|TUNNEL|AIRSHAFT|STATION$", re.I)
CITY = re.compile(r"CITY OF JERSEY CITY|THE CITY OF JERSEY", re.I)
VAC = re.compile(r"(^|[^H])VAC(ANT|\.|\s)|PARKING|PAVED|^LOT$", re.I)
PARK_DESC = re.compile(r"(^|[^A-Z])PARK($|[^A-Z])|PRIVATE PARK|PLAYGROUND|PLAYGRD|OPEN SPACE|TENNIS COURT|BALL ?FIELD|ATHLETIC FIELD|SWIM|^POOL$|ICE RINK|GOLF COURSE|COMMUNITY GARDEN", re.I)
PARK_OWNER = re.compile(r"PARK(S)? (COMMISSION|DEPT|DEPARTMENT)|DIVISION OF PARKS|SWIM CLUB|ICE RINK", re.I)
PARK_DISTRICT = re.compile(r"\bPARK\b|OPEN SPACE|RECREATION", re.I)
def excluded_public(owner, desc, block, lot, public_or_exempt, district=None):
    """Return a reason string if the lot is permanently excluded, else None."""
    k = f"{block}-{lot}"
    if k in FEATURED:
        return None
    o, d = owner or "", desc or ""
    if PARK_DESC.search(d) or PARK_OWNER.search(o) or (district and PARK_DISTRICT.search(district) and "OVERLAY" not in district.upper()):
        return "park or open space"
    if RAIL_OWNER.search(o):
        return "rail / transit owner"
    if public_or_exempt and RAIL_DESC.search(d):
        return "rail right-of-way or station"
    if CITY.search(o) and not VAC.search(d):
        return "city facility"
    return None
