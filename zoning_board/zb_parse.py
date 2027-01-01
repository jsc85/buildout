"""Zoning Board of Adjustment cases, 2021-2026, from the board's agendas on the city's open data portal
(datasets zoning-board-agendas-2021/2022, zoning-board-agenda-2023, zba-agendas-2024, zb-agendas-2025/2026; downloaded
Nov 2026 with share/get_zoning_board.py, converted with pdftotext -layout into agendas_txt/).

Each agenda lists cases with Case / For / Address / Block / Lot / Zone / Description, and (on revised agendas) the
outcome: APPROVED, DENIED, WITHDRAWN or CARRIED TO. One case appears on several agendas; the latest outcome wins.
Writes zb_cases.json (one row per case) and zb_cases.csv. Units and stories are read from the description.
Lots are matched to the 2026 tax list (core/out/jc_modiv.json) by block and lot; unmatched lots are kept as written.
"""
import re, os, json, glob, csv, collections, datetime
H = os.path.dirname(os.path.abspath(__file__))
MOD = json.load(open(os.path.join(H, "../../core/out/jc_modiv.json")))
MON = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september",
                                    "october", "november", "december"], 1)}
CASE = re.compile(r"Case\s*(?:No\.?|#)?\s*:?\s*(Z\s?\d{2,4}\s?-\s?\d{2,4})", re.I)
W = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11,
     'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18,
     'nineteen': 19, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70, 'eighty': 80, 'ninety': 90}
NUM = r"((?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[\s-]+(?:one|two|three|four|five|six|seven|eight|nine)|" + "|".join(sorted(W, key=len, reverse=True)) + r")"
def wval(t): return sum(W.get(x, 0) for x in t.lower().replace("-", " ").split())
def units(d):
    best = 0
    for m in re.finditer(r"(\d[\d,]*)\s*\)?\s*[- ]?\s*(?:new\s+)?(?:residential\s+|dwelling\s+|rental\s+|market[- ]rate\s+|affordable\s+|condominium\s+|apartment\s+)*(?:units?|apartments|homes)\b", d, re.I):
        try: best = max(best, int(m.group(1).replace(",", "")))
        except ValueError: pass
    for m in re.finditer(r"\b" + NUM + r"[\s-]*(?:\(\d+\)[\s-]*)?(?:new\s+|residential\s+|dwelling\s+|rental\s+|apartment\s+)*(?:units?|apartments|homes)\b", d, re.I):
        best = max(best, wval(m.group(1)))
    for m in re.finditer(r"\b" + NUM + r"[\s-]*(?:\(\d+\)[\s-]*)?family\b|(\d+)\s*\)?\s*[- ]?\s*family\b", d, re.I):
        best = max(best, wval(m.group(1)) if m.group(1) else int(m.group(2)))
    return best
def stories(d):
    best = 0
    for m in re.finditer(r"(\d+)\s*\)?\s*[- ]?\s*(?:story|stories|storey)", d, re.I): best = max(best, int(m.group(1)))
    for m in re.finditer(r"\b" + NUM + r"[\s-]*(?:\(\d+\)[\s-]*)?(?:story|stories|storey)", d, re.I): best = max(best, wval(m.group(1)))
    return best or None
def mdate(fn):
    y = re.search(r"(20\d\d)", fn); m = re.search(r"(" + "|".join(MON) + r")[_ ]*(\d{1,2})", fn, re.I)
    return datetime.date(int(y.group(1)), MON[m.group(1).lower()], int(m.group(2))).isoformat() if y and m else (y.group(1) if y else "")
def normcase(c):
    c = re.sub(r"\s", "", c).upper(); y, n = c[1:].split("-")
    return "Z%s-%s" % (y[-2:] if len(y) == 4 else y, n[-3:].zfill(3) if len(n) <= 3 else n.lstrip("0").zfill(3))
def lots_of(block, lots):
    out = []
    if not block: return out
    b = block.split(",")[0].strip().rstrip(".")
    for l in re.split(r",|&|\band\b", lots or ""):
        l = l.strip().strip(".")
        if not re.match(r"^\d+(\.\d+)?$", l): continue
        b2 = str(int(float(b))) if re.match(r"^\d+(\.0+)?$", b) else b
        k = "%s-%s" % (b2, l.rstrip("0").rstrip(".") if "." in l else l)
        out.append(k)
    return out
recs = []
for f in sorted(glob.glob(os.path.join(H, "agendas_txt", "*.txt"))):
    fn = os.path.basename(f); txt = open(f, errors="ignore").read(); dt = mdate(fn)
    if re.search(r"cancel", fn, re.I): continue
    ms = list(CASE.finditer(txt))
    for i, m in enumerate(ms):
        ch = txt[m.start(): ms[i + 1].start() if i + 1 < len(ms) else min(len(txt), m.start() + 4000)]
        flat = " ".join(ch.split())
        def fld(name, stops="Case|For|Address|Applicant|Attorney|Review Planner|Block|Lots?|Ward|Zone|Description|Variances?|Also carried|Deviations?|Waivers?"):
            r = re.search(name + r"\s*:\s*(.+?)(?=\s(?:" + stops + r")\s*(?:\(s\))?\s*:|\s\d{1,2}\.\s+Case|$)", flat, re.I)
            return r.group(1).strip() if r else ""
        blk = re.search(r"Blocks?\s*:?\s*([\d.,\s]+?)\s+Lots?\s*(?:\(s\))?\s*:?\s*([\d.,&\s]+(?:and\s+[\d.]+)?)", flat, re.I)
        desc = fld("Description") or fld("For")
        tail = flat[-400:]
        act = next((lab for pat, lab in [(r"\bAPPROVED\b", "approved"), (r"\bDENIED\b", "denied"), (r"\bWITHDRAWN\b", "withdrawn"),
                                         (r"\bDISMISSED\b", "dismissed"), (r"CARRIED TO|CARRIED\b|ADJOURNED TO", "carried")]
                    if re.search(pat, tail)), None)
        recs.append(dict(case=normcase(m.group(1)), date=dt, file=fn, kind=fld("For")[:120], addr=fld("Address")[:90],
                         applicant=fld("Applicant")[:80], zone=fld("Zone")[:80], desc=desc[:700],
                         block=blk.group(1).strip() if blk else "", lots=blk.group(2).strip() if blk else "", action=act))
by = collections.defaultdict(list)
for r in recs: by[r["case"]].append(r)
RANK = {"approved": 0, "denied": 1, "withdrawn": 2, "dismissed": 3, "carried": 5, None: 6}
cases = []
for c, ev in by.items():
    ev.sort(key=lambda e: e["date"])
    best = max(ev, key=lambda e: len(e["desc"]))
    decided = [e for e in ev if e["action"] in ("approved", "denied", "withdrawn", "dismissed")]
    status = decided[-1]["action"] if decided else ("carried; no decision in agendas" if ev[-1]["action"] == "carried" else "heard; outcome not in agendas")
    keys = []
    for e in sorted(ev, key=lambda e: e["date"], reverse=True):   # latest agenda first; keep lots that exist on the tax list
        ks = lots_of(e["block"], e["lots"])
        if ks and (not keys or (any(k in MOD for k in ks) and not any(k in MOD for k in keys))): keys = ks
    text = " ".join([best["kind"], best["desc"]])
    cases.append(dict(case=c, first=ev[0]["date"], last=ev[-1]["date"], meetings=len(ev), status=status,
                      kind=best["kind"], addr=best["addr"], applicant=best["applicant"], zone=best["zone"],
                      block=best["block"], lots=best["lots"], keys=keys, keys_on_tax_list=[k for k in keys if k in MOD],
                      units=units(text), stories=stories(text),
                      extension=bool(re.search(r"extension", best["kind"], re.I)),
                      refs=sorted(set(normcase(x) for x in re.findall(r"Z\s?\d{2,4}\s?-\s?\d{2,4}", best["desc"])) - {c}),
                      desc=best["desc"]))
# approvals known from later cases: extensions and amendments cite the original approval ("granted under case number Z19-041")
cited = collections.defaultdict(set)
for x in cases:
    for r_ in re.findall(r"(?:approv\w*|granted|amend\w*|extend\w*|extension)[^.]{0,120}?(Z\s?\d{2,4}\s?-\s?\d{2,4})", x["desc"], re.I):
        cited[normcase(r_)].add(x["case"])
# tax list evidence (2026): a proposed-building description means approved, not yet built; a building of about the approved
# size with a recent or unknown year means built
def roll(x):
    for k in x["keys_on_tax_list"]:
        bd = MOD[k].get("bdesc") or ""; yr = str(MOD[k].get("yr") or "")
        mu = re.search(r"(\d+)U", bd)
        if re.match(r"(PROP|PR\.)", bd): return "proposed on tax list"
        if x["units"] >= 5 and mu and int(mu.group(1)) >= 0.8 * x["units"] and (not yr.isdigit() or int(yr) >= 2016 or int(yr) < 1800): return "built (tax list)"
    return ""
for x in cases:
    x["cited_by"] = sorted(cited.get(x["case"], []))
    x["tax_list"] = roll(x)
    if x["status"] not in ("withdrawn", "denied", "dismissed"):
        if x["cited_by"] or x["tax_list"]: x["status"] = "approved (cited by later case or on tax list)"
cases.sort(key=lambda x: x["case"])
# lots the agenda text misreads (Nov 25, 2026): Z22-050 is The Avenir / West Side Square, block 9301 lot 30.01
KEY_FIX = {"Z22-050": ["9301-30.01"]}
for x in cases:
    if x["case"] in KEY_FIX: x["keys"] = x["keys_on_tax_list"] = KEY_FIX[x["case"]]
json.dump(cases, open(os.path.join(H, "zb_cases.json"), "w"), indent=0)
with open(os.path.join(H, "zb_cases.csv"), "w", newline="") as f:
    cols = ["case", "first", "last", "meetings", "status", "tax_list", "cited_by", "kind", "addr", "block", "lots", "keys_on_tax_list", "units", "stories", "zone", "applicant", "refs", "desc"]
    w = csv.writer(f); w.writerow(cols)
    for x in cases: w.writerow([";".join(x[k]) if isinstance(x[k], list) else x[k] for k in cols])
print("agenda entries", len(recs), "cases", len(cases))
print(collections.Counter(x["status"] for x in cases))
print("with lots on tax list", sum(1 for x in cases if x["keys_on_tax_list"]), "| with units", sum(1 for x in cases if x["units"]),
      "| approved with 5+ units", sum(1 for x in cases if x["status"].startswith("approved") and x["units"] >= 5 and not x["extension"]))
