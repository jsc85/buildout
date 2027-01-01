"""Flag lots belonging to PILOT / urban-renewal projects (2025 city PILOT list + 'Urban Renewal' owner entities)."""
import openpyxl, json, re, datetime as dt, collections
ws=openpyxl.load_workbook('pilot/pilots.xlsx',data_only=True)['Combined']
P=[r for r in ws.iter_rows(min_row=4,values_only=True) if r[0] and r[1] and isinstance(r[4],(int,float))]
L=json.load(open('lots_joined.json'))
STOP=r"\b(U\.?\s?R\.?|URBAN|RENEWAL|LLC|L\.L\.C|INC|CO|COMPANY|CORP|LP|L\.P|THE|OWNER|ASSOC|ASSOCIATES|ASSO)\b"
def norm(s):
    s=re.sub(r"[%].*","",(s or "").upper()); s=re.sub(r"[^A-Z0-9 ]"," ",s); s=re.sub(STOP," ",s); return " ".join(s.split())
UR=re.compile(r'URBAN RENEW|\bU\.?\s?R\.?(\s|,|$)|\bUR\b|\bU\.R\.C')
def yr(s):
    if isinstance(s,(dt.datetime,dt.date)): return s.year
    try: return int(str(s).strip()[-4:])
    except: return None
pl={}
ENT=re.compile(r'\b(L\.?L\.?C|L\.?P|INC|CORP|ASSOC\w*|CO|COMPANY|OWNER|HOLDINGS?|PARTNERS|U\.?R)\b')
for r in P:
    n=norm(r[0])
    if len(n.split())<2: continue
    pat=re.compile(r"(^|\s)"+re.escape(n)+r"(\s|$)")
    for x in L:
        o=norm(x.get('owner'))
        if o and pat.search(o) and ENT.search((x.get('owner') or '').upper()):
            pl[(x['block'],x['lot'])]={"name":r[0],"type":r[1],"start":yr(r[2]),"end":yr(r[3]),"pilot":r[4],"full":r[6]}
# false name matches (Oct 2026 audit): "51 JOURNAL SQUARE I/II LLC" own old low buildings on Kennedy Blvd; the list's
# "JOURNAL SQUARE I/II" PILOTs (2017 / 2021) are the Journal Squared towers at 615 / 605 Pavonia Ave.
for _k in [("10601", "51"), ("10602", "9"), ("15403", "29")]:   # + 46 State St (1918 warehouse); the "ASH STREET" PILOT is 6 Ash St (17503-1.02)
    pl.pop(_k, None)
out={}
for x in L:
    k=(x['block'],x['lot'])
    if k in pl: out["%s|%s"%k]=pl[k]
    elif UR.search((x.get('owner') or '').upper()): out["%s|%s"%k]={"name":x.get('owner'),"type":"urban renewal entity","start":None,"end":None}
json.dump(out,open('pilot_lots.json','w'),indent=0)
print('flagged',len(out),'via list',len(pl))

# ---- second pass: project names that are street addresses ("234 SUYDAM AVE", "160 FIRST STREET U.R.")
SUFMAP = {"ST": "ST", "STREET": "ST", "AVE": "AVE", "AVENUE": "AVE", "BLVD": "BLVD", "BOULEVARD": "BLVD", "DR": "DR",
          "DRIVE": "DR", "PL": "PL", "PLACE": "PL", "RD": "RD", "ROAD": "RD", "CT": "CT", "COURT": "CT", "SQ": "SQ", "SQUARE": "SQ"}
def parse_addr(s):
    s = re.sub(r"\b(U\.?\s?R\.?|URBAN.*|LLC.*|APTS.*)$", "", s.upper().replace("NY AVE", "NEW YORK AVE")).strip()
    m = re.match(r"^(\d+)(?:\s*-\s*(\d+))?\s+(.+)$", s)
    if not m:
        return None
    words = re.sub(r"[^A-Z0-9 ]", " ", m.group(3)).split()
    suf = None
    if words and words[-1] in SUFMAP:
        suf = SUFMAP[words.pop()]
    if not words or words[0] in ("UR", "U"):
        return None
    return int(m.group(1)), int(m.group(2) or m.group(1)), " ".join(words), suf
lot_addr = collections.defaultdict(list)
for x in L:
    pa = parse_addr(x.get("addr") or "")
    if pa:
        lot_addr[pa[2]].append((pa, x))
named = {v["name"] for v in out.values()}
n_addr = 0
for r in P:
    if r[0] in named:
        continue
    pa = parse_addr(r[0])
    if not pa:
        continue
    for (a, x) in lot_addr.get(pa[2], []):
        if a[0] <= pa[0] <= a[1] and (pa[3] is None or a[3] is None or pa[3] == a[3]):
            k = "%s|%s" % (x["block"], x["lot"])
            if k not in out or out[k]["type"] == "urban renewal entity":
                out[k] = {"name": r[0], "type": r[1], "start": yr(r[2]), "end": yr(r[3]), "pilot": r[4], "full": r[6], "by": "address"}
                n_addr += 1
json.dump(out, open('pilot_lots.json', 'w'), indent=0)
print("address matches", n_addr, "total flagged", len(out))

# ---- third pass (Oct 29): list entries named by an address that the two passes above missed, matched with the shared
# address matcher (core/address, from the addresses-and-owners project: USPS street names, ranges, name variants such
# as "70 COLUMBUS" -> Columbus Dr). Accepted only when the match is exact, the street suffix as written agrees
# ("33 PARK AVE" is not 33 Park St), and the lot carries a PILOT or abated part on the tax list. Everything else is
# written to pilot/address_candidates.csv for review, not used.
import sys as _sys, csv as _csv
_sys.path.insert(0, "core/address")
from match_address import Matcher
from jc_address import parse_street
_M = Matcher("core/address/jc_address_lookup.csv", "core/address/jc_street_names.csv")
_JM = json.load(open("core/out/jc_modiv.json"))
named = {v["name"] for v in out.values()}
_cand, n_m = [], 0
for r in P:
    if r[0] in named or not re.match(r"^\s*\d", str(r[0])):
        continue
    t = re.sub(r"\b(U\.?\s?R\.?|URBAN.*|LLC.*|APTS.*)$", "", str(r[0]).upper()).strip()
    res = _M.match(t)
    k_ = res.get("lot_id") or ""
    st_in = parse_street(t, jc=True)["street"] or ""
    suf_ok = len(st_in.split()) < 2 or res.get("street", "").split()[-1:] == st_in.split()[-1:]
    jm = _JM.get(k_, {})
    has_pilot = bool(jm.get("pilot_part") or jm.get("net_exempt") or any(s.startswith("40A:2") for s in jm.get("statute", [])))
    ok = res.get("method") == "exact" and suf_ok and has_pilot
    ok_k = "%s|%s" % tuple(k_.split("-", 1)) if k_ else ""
    taken = ok and ok_k in out and out[ok_k]["type"] != "urban renewal entity"
    if ok and not taken:
        out[ok_k] = {"name": r[0], "type": r[1], "start": yr(r[2]), "end": yr(r[3]), "pilot": r[4],
                                                 "full": r[6], "by": "address matcher"}
        n_m += 1
    _cand.append([r[0], r[4], k_, res.get("street"), res.get("method"), res.get("confidence"), jm.get("loc", ""),
                  ("lot already matched to " + out[ok_k]["name"]) if taken else "used" if ok else "not used: " + ("no match" if not k_ else "suffix differs" if not suf_ok else
                  "not exact" if res.get("method") != "exact" else "lot has no PILOT / abated part")])
with open("pilot/address_candidates.csv", "w", newline="") as f_:
    w_ = _csv.writer(f_); w_.writerow(["list_name", "pilot_2025", "lot", "street", "method", "confidence", "lot_address", "decision"])
    w_.writerows(_cand)
json.dump(out, open('pilot_lots.json', 'w'), indent=0)
print("address-matcher matches", n_m, "total flagged", len(out))

# ---- fourth pass (Dec 14, 2026, user-confirmed addresses): list entries the passes above missed or put on the wrong lot.
#   "Liberty Waterfront U.R."  -> 25 Hudson St (Liberty Terrace condominium; the lot carries the long-term PILOT statute)
#   "M.L.King Dr. U.R."        -> 418 M.L. King Drive (15-home condominium with the long-term PILOT statute), not 83 M.L. King Drive
#   "BERGEN COURT, INC."       -> 242 Bergen Ave
#   "475 CLAREMONT"            -> 3 Greenwich Dr (Claremont Lofts / The Lofts II; agreement ended June 2025)
#   "456 GRAND"                -> 460 Grand St
HAND = {"Liberty Waterfront U.R.": "14503|4", "M.L.King Dr. U.R.": "21305|38", "BERGEN COURT, INC.": "23102|53",
        "475 CLAREMONT": "21701|2", "456 GRAND": "13801|6"}
_byname = {str(r[0]).strip(): r for r in P}
for nm, k_ in HAND.items():
    r = _byname.get(nm)
    if not r: print("hand: not on list", nm); continue
    for kk in [kk for kk, v in out.items() if v.get("name") == nm and kk != k_]:   # drop the name from any other lot
        out.pop(kk)
    out[k_] = {"name": r[0], "type": r[1], "start": yr(r[2]), "end": yr(r[3]), "pilot": r[4], "full": r[6], "by": "hand (Dec 14, 2026)"}
json.dump(out, open('pilot_lots.json', 'w'), indent=0)
print("hand matches", len(HAND), "total flagged", len(out))
