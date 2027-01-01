"""Corrections to pb_approvals.json from the two sync-difference files (Dec 23, 2026; projects/changes/). Run from buildout/ after
fixes_2026-12-23.py. Safe to rerun."""
import csv, json, re
P = "pb_approvals.json"; A = json.load(open(P)); by = {c: a for a in A for c in a["cases"]}
EG = "city case records (EnerGov, Dec 2026)"
def up(case, **k):
    if case in by: by[case].update(k)
for r in csv.DictReader(open("../projects/changes/sync_differences_population_2026-12-23.csv", encoding="utf-8-sig")):
    if r["field"] == "board_approvals.status" and r["your_value"] == "approved":
        c = re.search(r"[PZ]\d{2,4}-\d{3,4}", r["your_source"]).group(0)
        if c in by and by[c]["status"].startswith("heard"): by[c]["status"] = "approved (" + EG + ")"
up("P2025-0129", units=791, note="791 homes approved; an 840-home, 55-story application is on hold since Dec 18, 2026")
up("P2025-0187", units=50, note="amended from 51 to 50 homes"); up("P2024-0110", units=8, note="amended to 8 homes"); up("P2023-0024", units=10, note="10 homes, 1 affordable")
up("P23-056", units=6, note="6 homes"); up("P2024-0203", units=20, note="20 homes; filed Oct 31, 2024"); up("P2025-0161", units=14, note="14 homes")
up("P2024-0026", keys=["17504-16"], note="306 Johnston Ave is 17504-16; 1704-16 is 611 Palisade Ave")
up("P2024-0117", pending=True, note="the cited case is a voided application on another lot (4601-42); no decision found for 24 Bright St")
up("P2024-0006", note="648 homes approved Jan 28, 2025. A larger plan (P2026-0119, 1,033 homes, 47 stories) is pending and not counted (user, Dec 23, 2026)")
up("P22-200", keys=["23802-1.01"], note="67 homes, 176 West Side Ave, built 2026. Was on 23801-1, which is 236 West Side Ave, another owner's property")
drop = {"P21-027": "203 Baldwin Ave: approval withdrawn (P2024-0201)", "P2026-0090": "274-276 Columbia Ave: approval expired"}
A = [a for a in A if not set(a["cases"]) & set(drop)]
A = [a for a in A if not ("LEMBECK" in (a["addr"] or "").upper() and "18503-2" in a["keys"])]      # built on 29504-36; 18503-2 and -9 are other addresses
json.dump(A, open(P, "w"), indent=1); print(len(A), "approvals")
