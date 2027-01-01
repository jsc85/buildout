"""Apply a Planning Board agenda pull (jc_planning_agendas.py's new_business.csv) to pb_approvals.json.

Usage: python3 planning_board/apply_pull.py planning_board/data/new_business_2026_pull_2026-12-15.csv   (run from buildout/)

What it does
  1. For every case already in pb_approvals.json, moves `last` to the latest meeting in the pull where it is later.
  2. Applies the home-count changes and new cases listed below, which were checked by hand against the agenda text
     (the pull has hearing dates and descriptions but no decisions, so new cases go in as "heard; outcome not in
     files" unless a decision is known from elsewhere).
Cases whose lots are already covered by another source in the project schedule (49 Fisk St phase 2, 565 Communipaw Ave,
54 Jones St, 310 Washington St) are not added again here.
It is safe to re-run: changes are set, not added.
"""
import csv, json, sys, datetime, collections

PULL = sys.argv[1] if len(sys.argv) > 1 else "planning_board/data/new_business_2026_pull_2026-12-15.csv"
A = json.load(open("pb_approvals.json"))


def d_of(s):
    for f in ("%Y-%b-%d", "%Y-%m-%d"):
        try: return datetime.datetime.strptime(s, f).date()
        except (ValueError, TypeError): pass
    return None


def fmt(d): return f"{d.year}-{d.strftime('%b')}-{d.day}"


R = list(csv.DictReader(open(PULL, encoding="utf-8")))
last = collections.defaultdict(lambda: datetime.date(1900, 1, 1))
for r in R:
    if r["case_number"]: last[r["case_number"]] = max(last[r["case_number"]], d_of(r["meeting_date"]))

moved = 0
for a in A:
    ds = [last[c] for c in a["cases"] if c in last]
    if ds and max(ds) > (d_of(a["last"]) or datetime.date(1900, 1, 1)):
        a["last"] = fmt(max(ds)); moved += 1

# ---- home counts changed by later agendas (case in the model -> (homes, extra case, note))
CHANGE = {
    "P2025-0244": (1454, None, "Aug 25 - Oct 5, 2026 agendas: two towers, 710 + 744 = 1,454 homes (model had 1,483 from an earlier agenda)"),
    "P2025-0161": (13, None, "Sep 29, 2026 agenda: 13 homes (model had 14)"),
    "P2024-0243": (16, None, "Nov 10, 2026: four new applications (P2026-0109 to P2026-0112), one 5-story building with 4 homes on each "
                             "lot, 16 in all, in place of the 32 homes approved in 2025"),
    "P21-120": (338, "P2026-0124", "Dec 8, 2026 amended site plan (P2026-0124): 338 homes, down 27 from 365"),
}
for a in A:
    if "P2024-0243" in a["cases"]:
        for c_ in ("P2026-0109", "P2026-0110", "P2026-0111", "P2026-0112"):
            if c_ not in a["cases"]: a["cases"].append(c_)
        a["last"] = "2026-Nov-10"
    for c, (n, extra, note) in CHANGE.items():
        if c in a["cases"]:
            a["units"] = n; a["note"] = note
            if extra and extra not in a["cases"]: a["cases"].append(extra)
            if extra and extra in last: a["last"] = fmt(max(d_of(a["last"]), last[extra]))

# ---- cases not in the model before (5+ homes or small but new); keys are tax-list lots
NEW = [
    dict(keys=["7101-1"], units=561, stories=24, status="approved (news)", cases=["P2025-0184", "P2025-0185"],
         addr="235 16th St (Holland Gardens)", last="2026-Jul-28", built=False,
         note="Housing Authority with WinnDevelopment: 753 homes (621 in a 24-story building, 132 in an 8-story building with a "
              "library), approved Jul 28, 2026 (Jersey Digs; New York YIMBY). It replaces the 192 public-housing homes one for one; "
              "the tax list shows 0 homes on the lot, so the model counts the net gain of 561."),
    dict(keys=["10901-117", "10901-113", "10901-134"], units=39, stories=3, status="heard; outcome not in files (likely approved)",
         cases=["P2025-0101", "P2025-0102"], addr="455 3rd St", last="2026-Jan-27", built=False,
         note="three buildings on a subdivided lot: 26 homes (affordable housing overlay), 3 homes, and 5 townhouses with 10 homes"),
    dict(keys=["23501-35", "23501-36"], units=17, stories=None, status="heard; outcome not in files (likely approved)",
         cases=["P2026-0026"], addr="13 Bostwick Ave", last="2026-Dec-8", built=False, note="17 homes (2 affordable), affordable housing overlay"),
    dict(keys=["10202-9"], units=11, stories=3, status="heard; outcome not in files (likely approved)",
         cases=["P2026-0048"], addr="126 Logan Ave", last="2026-Dec-8", built=False, note="11 homes (1 affordable), affordable housing overlay"),
    dict(keys=["604-5"], units=8, stories=3, status="heard; outcome not in files (likely approved)",
         cases=["P2026-0090"], addr="274-276 Columbia Ave", last="2026-Oct-27", built=False,
         note="lot split in two, a 4-family building plus an ADU on each"),
    dict(keys=["4601-37"], units=7, stories=3, status="heard; outcome not in files (likely approved)",
         cases=["P2026-0009"], addr="179 Liberty Ave", last="2026-Oct-27", built=False, note="7 homes"),
    dict(keys=["2103-25"], units=4, stories=3, status="heard; outcome not in files (likely approved)",
         cases=["P2026-0098"], addr="184 South St", last="2026-Dec-8", built=False, note="4 homes plus an ADU"),
]
# Dec 22, 2026 (user's tenant research, checked against Jersey Digs)
NEW += [
    dict(keys=["10901-65.01", "10901-67.01"], units=2088, stories=27, status="approved (preliminary approval Nov 25, 2025; final approval still needed)",
         cases=["P2024-0134"], addr="180 Baldwin Avenue", last="2025-Nov-25", built=False, note="six 27-story towers in six phases, 2,088 homes, no affordable homes; ~114,000 sq ft of offices (Jersey Digs, Dec 2, 2025)"),
    dict(keys=["17505-10", "17505-11"], units=30, stories=5, status="prior approval (extension/amendment)",
         cases=["P2023-0055"], addr="326 Johnston Avenue", last="2025-Feb-4", built=False, note="one 30-home building across both lots (approved 2023; 3 affordable homes proposed in AF-2024-0005); was 44 homes / 5 stories from the agenda text (tenant research, Dec 22, 2026)"),
]
NEW += [
    dict(keys=["15401-12", "15401-13", "15401-14", "15401-15", "15401-16", "15401-17", "15401-18", "15401-19", "15401-20", "15401-21", "15401-22", "15401-23", "15401-24", "15401-25"], units=235, stories=6, status="approved (Oct 2025)", homes_under_way=60,
         cases=["P2023-0107"], addr="590 Grand Street", last="2025-Oct-7", built=False, note="Mecca: three buildings, 235 homes (24 affordable), approved October 2025. Building 1 (6 stories, 60 homes, two shops) is under construction: foundation permit May 22, 2026, construction permit Oct 2, 2026. No building permits found for the other two (tenant research, Dec 22, 2026)"),
    dict(keys=["17403-1", "17403-2"], units=35, stories=6, status="prior approval; under construction",
         cases=["P2024-0173", "P21-149"], addr="359 Johnston Avenue", last="2025-Jun-24", built=False, note="under construction: 6 stories, 35 homes; construction permit May 19, 2026 (tenant research, Dec 22, 2026)"),
]
have = {c for a in A for c in a["cases"]}
added = 0
for n in NEW:
    old = next((a for a in A if set(a["cases"]) & set(n["cases"])), None)
    if old: old.update(n)
    else: A.append(n); added += 1

# ---- lot corrections (Dec 15, 2026, from the population chat): case -> (lots to drop, lots to set or None)
KEYFIX = {"P22-097": (set(), ["11603-51.01"]),           # 400-420 Marin Blvd is The Everton, 99 Provost St (population chat, Dec 15 late)
          "P2024-0171": (set(), ["21501-20.01", "21501-19.01"])}       # Canal Crossing phase 1: 900 Garfield Ave and 21501-19.01
for a in A:
    for c, (drop, setk) in KEYFIX.items():
        if c in a["cases"]:
            a["keys"] = setk if setk else [k for k in a["keys"] if k not in drop]

# ---- approvals that lapsed (population chat, EnerGov board case status pulled Dec 15, 2026)
DROP = {"P2025-0199"}      # 352 Luis Munoz Marin Blvd: sixth extension denied, approval lapsed
A = [a for a in A if not set(a["cases"]) & DROP]

for a in A:
    if "P20-145" in a["cases"]: a.update(addr="170-174 Monticello Ave", note="under construction, expected to open 2027 (other chat, Dec 22, 2026); separate from 143-145 Monticello Ave (P21-059), which hasn't started")
for a in A:   # some agenda addresses run on into the reviewing planner's name
    a["addr"] = re.sub(r"\s*Review Planner:.*$", "", a["addr"] or "") or a["addr"]
json.dump(A, open("pb_approvals.json", "w"), indent=1)
print(f"pull {len(R)} entries; last date moved on {moved} groups; {len(CHANGE)} home counts changed; {added} groups added; {len(A)} groups")
