"""Corrections to pb_approvals.json found when the 1,500-homes-an-acre test was dropped (Dec 22, 2026). Run from buildout/. Safe to rerun."""
import json
P = "pb_approvals.json"; A = json.load(open(P)); by = {c: a for a in A for c in a["cases"]}
def up(case, **k):
    if case in by: by[case].update(k)
HOME = ["7904-5", "7904-6", "7904-7", "7904-8.01", "7904-9", "7904-10", "7904-11"]
up("P2025-0133", keys=HOME, units=1517, stories=47, status="approved Aug 11, 2026",
   note="Homestead Market, 547-559 Summit Ave: 863 + 654 homes. Was on block 7905 (Van Reipen houses); the lots are in 7904 (Namdar redevelopment agreement, Bk 10029 Pg 75)")
up("P2025-0067", status="approved Jun 9, 2026", note="8-16 Lott St / 625-629 Newark Ave: 1,049 homes; $390M construction loan Sep 2026, completion expected May 2029 (Jersey Digs, Sep 17, 2026). Foundation permit Aug 2026; no groundbreaking date announced")
up("P22-014", keys=["9403-16", "9403-16.01"], note="lot 16.01 (the main lot) added; only the sliver, lot 16, had been matched")
up("P2024-0200", keys=["15302-1", "15302-47"], status="approved May 27, 2025", note="the site runs through to 57 Clifton Pl (lot 47, same owner; Jersey Digs gives 0.23 acres)")
up("P2023-0071", keys=["6304-29", "6304-30", "6304-31", "6304-32"], note="all four lots of 76-82 Liberty Ave (agenda, Jul 9, 2024)")
up("P20-169", keys=["15802-37"], status="approved Jan 4, 2022", note="block is 15802, not 18502 (84 Sackett St)")
up("P2025-0169", pending=True, status="pending; carried to Feb 9, 2027", note="696 homes; a court has barred the board from considering the parts that use city land on West St (Nov 2026, preliminary). Valued at the zoning estimate")
up("P2025-0244", pending=True, status="pending; carried to Jan 26, 2027", note="Two towers, 710 + 744 = 1,454 homes, 146 affordable. Namdar was named redeveloper about Jun 2026; the Planning Board has carried the case since June (Dec 8, 2026 agenda). Valued at the zoning estimate")
up("P2024-0126", stories=19)   # 853 Jersey Ave: buildings of 13, 19 and 3 stories; the file had 3
up("P2024-0213", keys=["21509-3"], status="approved Jan 13, 2026", note="33 Pacific Ave: 99 homes, 15 affordable; was on 21508-3, an unrelated lot (Jersey Digs, Feb 3, 2026; agreement Bk 9809 Pg 263)")
for c_ in [a["cases"][0] for a in A if (a.get("addr") or "").startswith("176 Halladay")]: up(c_, status="approved Oct 13, 2026", note="96 homes, 10 affordable (Jersey Digs)")
A = [a for a in A if "P2023-0093" not in a["cases"]]   # 42-46 Van Nostrand Ave is a two-lot minor subdivision in R-1, not 515 homes / 27 stories
json.dump(A, open(P, "w"), indent=1); print(len(A), "approvals")
