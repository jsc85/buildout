"""Corrections to pb_approvals.json from the Dec 23, 2026 files (building changes and county register answers). Run from buildout/. Safe to rerun."""
import json
P = "pb_approvals.json"; A = json.load(open(P)); by = {c: a for a in A for c in a["cases"]}
def up(case, **k): by[case].update(k)
def add(keys, units, stories, status, cases, addr, last, note):
    if cases[0] in by: by[cases[0]].update(keys=keys, units=units, stories=stories, status=status, note=note); return
    a = dict(keys=keys, units=units, stories=stories, status=status, cases=cases, addr=addr, last=last, built=False, note=note)
    A.append(a); by.update({c: a for c in cases})
up("P2025-0067", note="8-16 Lott St / 625-629 Newark Ave: 1,049 homes, 105 affordable, 26 hotel rooms. $390M construction financing Sep 2026: a $310M senior loan (Affinius; recorded, Bk 21019 Pg 54) and $80M of mezzanine debt; completion expected May 2029. Foundation permit B-26-1570 issued Sep 9, 2026; no record that work has started. Lots 16-23 were consolidated as lot 16.01 (Bk 10010 Pg 995)")
# 54 Jones St had been merged with 25 Cottage St (The Greyson, built): the lot is 54 Jones St's
if "P2025-0019" in by["P20-172"]["cases"]:
    by["P20-172"].update(cases=["P20-172", "P20-176"], keys=["7903-20.01"], last="2022"); del by["P2025-0019"]
add(["10704-38.01"], 190, 31, "approved Sep 23, 2025; amendment heard Oct 27, 2026", ["P2025-0019", "P2026-0087"], "54 Jones Street", "2026-Oct-27",
    "190 homes, 21 affordable (agreement, Bk 10028 Pg 805). The Oct 27, 2026 agenda calls it approved; the amendment adds a mezzanine and one story")
# 35 Fairview Ave is on 16703-9; 15701-3 is the gas station at 457 Grand St
if by["P2023-0044"] is not by["P2026-0051"]:
    A.remove(by["P2023-0044"]); by["P2026-0051"].update(cases=["P2026-0051", "P2023-0044"], stories=4, note="approval and extension are both on 16703-9 (Dec 23, 2026)")
up("P2025-0039", status="approved (building permit B-26-1597, Nov 5, 2026)", note="170 homes, 18 affordable on site (Bk 9873 Pg 784; the 65 Woodward St agreement). A sale may be pending: notice of settlement recorded Dec 11, 2026")
up("P2025-0068", units=378, note="597 Marin Blvd / 166 14th St: 17 stories, 378 homes, 407 hotel rooms, approved (EnerGov, Dec 23, 2026; was 344 homes)")
up("P2025-0102", status="approved, conditions pending (EnerGov, Dec 23, 2026)")
for c in ("P2026-0026", "P2026-0048"): up(c, pending=True, status="pending: application filed, no decision (EnerGov, Dec 23, 2026)")
EG = "approved (EnerGov, Dec 23, 2026)"
add(["9802-34"], 31, 8, EG, ["P2024-0082"], "388 7th St", "2024", "filed Apr 24, 2024")
add(["9606-41", "9606-42"], 30, 6, EG, ["P23-085"], "549-551 Pavonia Ave", "2023", "filed Apr 18, 2023; 4 homes there now")
add(["9706-12"], 19, 6, EG, ["P2024-0203"], "475 Newark Ave", "2024", "filed Oct 31, 2024")
add(["14906-20"], 6, 4, EG, ["Z2023-0024"], "2624 Kennedy Blvd", "2023", "Zoning Board; filed Dec 7, 2023")
# finished in 2026 (city inspection records, EnerGov): the notes and flags still described them as not started
up("P21-119", built=True, status="approved; built 2026", note="3 Acres phase 2, 70 Mallory Ave, 189 homes: electrical and plumbing temporary-occupancy inspections passed Oct 2026. The tax list's 6S-F is the old industrial building it replaced")
up("P22-200", built=True, status="approved; built 2026", note="67 homes at 176 West Side Ave: building temporary-occupancy inspection partly passed and electrical passed, Nov 2026")
up("P2023-0095", built=True, status="approved; built 2026", note="42-46 Cottage St, 45 homes: electrical temporary-occupancy inspection passed Nov 2026")
json.dump(A, open(P, "w"), indent=1); print(len(A), "approvals")
