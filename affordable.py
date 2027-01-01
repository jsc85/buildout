"""Recently built / regulated affordable housing: not a redevelopment candidate (user rule).
A lot counts when it has a building with 4+ homes and any of:
  - matched to an Affordable or Mixed Income project on the city's 2025 PILOT list
  - owner is a housing authority, senior/elderly or LIHTC housing entity, or a known affordable manager
  - owner is a limited partnership (the usual tax-credit structure) with 8+ homes
and it was built 1990 or later, has no recorded year, or is on the PILOT list."""
import json, re
F = {tuple(k.split("|")): v for k, v in json.load(open("pilot_lots.json")).items()}
OWN = re.compile(r"HOUSING AUTH|SENIOR CITIZENS HOUSING|SENIOR HOUSING|ELDERLY|LIHTC|HABITAT|COMMUNITY REAL(I)?TY|RESURRECTION HOUSE|PRESERVATION|OCEAN POINTE|VILLA BORINQUEN|VILLAGE TOWNHOUSE|URBAN LEAGUE|CATHOLIC CHARIT|EPISCOPAL", re.I)
# names of affordable / mixed-income projects on the 2025 PILOT list whose owners didn't match by name
LISTED = re.compile(r"MID CITY|AUDUBON|AUDOBON|WOODWARD|BARBARA'?S PLACE|LAFAYETTE (SR|SENIOR|FAM|COMM)|SALEM LAFAYETTE|OCEAN TOWERS|MT\.? ?CARMEL|J\.?H\.? ?& ?R\.?C|JHRC|NEW COMMUNITY|GS FC PEP|ROSEVILLE|GLORIA ROBINSON|\bAHM\b|PRESIDENTIAL TOWER|VOLUNTEERS OF AM|TOY FACTORY|BERNIUS|MONTGOMERY (SENIOR|GARDENS|GATEWAY)|WEBB APART|EMANUEL REALTY|FORREST SENIOR|PADUA COURT|FRED W\.? MARTIN|GLENNVIEW|PACIFIC LANDING|ST\.? BRIDGET|OCEAN GREEN|CAPAJC|45-51 MLK|BRAMHALL,? L\.?P|STORMS AVE\.? ?ELDERLY|BOSTWICK COURT|LEXINGTON MANOR|KENNEDY BLVD\.? ?APTS|VAN WAGENEN (I|II) URBAN|PROJECT HOME|FAIRMOUNT HOTEL|VILLA BORINQUEN|LET'?S CELEBRATE|OCEAN MLK|GENESIS", re.I)
LP = re.compile(r"(,|\s)L\.?\s?P\.?(\s|$|%|,)|LIMITED PARTNERSHIP", re.I)
def affordable(x):
    u = x.get("units") or 0
    v = F.get((x["block"], x["lot"])) or {}
    o = (x.get("owner") or "")
    y = x.get("yr_built")
    built = u >= 4 or (x.get("stories") or 0) >= 2
    if built and v.get("type") in ("Affordable Housing", "Mixed Income Housing"):
        return f"affordable housing on the 2025 PILOT list ({v['name']})"
    if built and LISTED.search(o):
        return "affordable housing on the 2025 PILOT list"
    if u < 4:
        return None
    if y is not None and y < 1990:
        return None
    if OWN.search(o):
        return "affordable / senior housing owner"
    if LP.search(o) and u >= 8:
        return "tax-credit style partnership owner"
    return None
