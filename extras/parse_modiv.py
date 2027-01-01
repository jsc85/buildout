"""Parse the Hudson County MOD IV file (fixed width, Division of Taxation layout) into per-lot records for Jersey City (0906).
Values are assessed values (2026 tax list). Condo units (qualifiers) are summed into their block-lot."""
import json, collections, sys
SRC = sys.argv[1] if len(sys.argv) > 1 else "modiv/raw/Hudson 26 RE.txt"
F = dict(block=(5, 13), lot=(14, 22), qual=(23, 33), cls=(56, 58), loc=(59, 83), bdesc=(84, 98), ldesc=(99, 118),
         acre=(119, 127), zoning=(168, 171), owner=(176, 210), street=(211, 235), city=(236, 260), zip=(261, 269),
         deed_date=(307, 312), price=(313, 321), epl=(360, 366), statute=(379, 390), facility=(391, 410),
         bclass=(411, 415), yr=(416, 419), land=(421, 429), impr=(430, 438), net=(439, 447), lasttax=(601, 609),
         prior_net=(683, 691), use=(560, 562))
def key_part(s):
    s = s.rstrip()
    base, suf = s[:5].strip(), s[5:].strip()
    base = base.lstrip("0") or "0"
    return base + ("." + suf if suf else "")
def num(s):
    s = s.strip()
    try: return int(s)
    except ValueError: return 0
out = {}
for line in open(SRC, encoding="latin-1"):
    if not line.startswith("0906"): continue
    g = {k: line[a - 1:b] for k, (a, b) in F.items()}
    k = f'{key_part(g["block"])}-{key_part(g["lot"])}'
    q = g["qual"].strip()
    r = out.get(k)
    if r is None:
        r = out[k] = dict(cls=collections.Counter(), loc=g["loc"].strip(), bdesc=g["bdesc"].strip(), land=0, impr=0, net=0,
                          lasttax=0.0, units=0, quals=0, street=g["street"].strip(), city=g["city"].strip(), zip=g["zip"].strip(),
                          statute=set(), facility=g["facility"].strip(), yr=g["yr"].strip(), acre=num(g["acre"]) / 10000,
                          deed_date=g["deed_date"].strip(), price=num(g["price"]), owner=g["owner"].strip())
    r["cls"][g["cls"].strip()] += 1
    r["land"] += num(g["land"]); r["impr"] += num(g["impr"]); r["net"] += num(g["net"])
    lt = g["lasttax"].strip()
    if lt.isdigit(): r["lasttax"] += int(lt) / 100
    r["quals"] += 1 if q and q not in ("HM",) else 0
    if g["statute"].strip(): r["statute"].add(g["statute"].strip())
for r in out.values():
    r["cls"] = r["cls"].most_common(1)[0][0]; r["statute"] = sorted(r["statute"])
json.dump(out, open("modiv/jc_modiv.json", "w"))
print("lots", len(out))
c = collections.Counter(r["cls"] for r in out.values()); print(c.most_common(20))
print("statutes", collections.Counter(s for r in out.values() for s in r["statute"]).most_common(15))
print("yr filled", sum(1 for r in out.values() if r["yr"].strip("0 ")), "owner filled", sum(1 for r in out.values() if r["owner"]))
