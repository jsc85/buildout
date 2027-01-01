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
for _k in [("10601", "51"), ("10602", "9")]:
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
