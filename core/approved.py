"""Approved but not started (user, Oct 2026). The 2026 tax roll marks approved projects with a "PROP."/"PR." building
description. A project counts as under way only if the roll already carries real improvement value for it (at least
$500,000 as of Oct 1, 2025) or 2025-26 construction reports show work on site. The rest are approved but not started:
their land is still open, so they're valued like any other site (an approval can lapse or change)."""
import json, os, re
UNDER_WAY_REPORTED = {("7102", "7")}   # 619 Grove St (St. Lucy's tower): vertical in 2026 reports, roll shows $100K
MIN_IMPROVEMENT = 500_000
_MP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "modiv_lots.json")
_M = json.load(open(_MP))["lots"] if os.path.exists(_MP) else {}
PROP_RE = re.compile(r"^(PROP|PR\.)", re.I)
BLDG_RE = re.compile(r"\d+\s*S\b|\d+\s*S-|\d+U\b|\d+U-", re.I)
def not_started(block, lot, desc):
    # only proposed buildings (stories or homes in the description); "PROP ROADWAY", "PROP PARK" etc. are public land
    if not PROP_RE.match(desc or "") or not BLDG_RE.search(desc or "") or (block, lot) in UNDER_WAY_REPORTED:
        return False
    m = _M.get(f"{block}-{lot}")
    return bool(m) and (m[1] or 0) < MIN_IMPROVEMENT
