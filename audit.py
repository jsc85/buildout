"""Audit: lots that look like redevelopment candidates but aren't counted in either view."""
import json, re, collections, sys
sys.path.insert(0, ".")
L = json.load(open("lots_joined.json")); M = {(m["block"], m["lot"]): m for m in json.load(open("model.json"))}
rows = []
for x in L:
    k = (x["block"], x["lot"]); m = M.get(k)
    a = x["area_sqft"]
    if a < 20000: continue
    o = (x.get("owner") or "").upper(); d = (x.get("bldg_desc") or "").upper()
    if "CONDO" in o or d == "COMMON AREA": continue
    counted_cur = m and m["category"] != "built out / recent" and (m.get("gap_hist") or 0) > 0
    counted_rz = m and (m.get("rz_upside") or 0) > 0
    if counted_cur or counted_rz: continue
    u = x.get("units") or 0
    fa = max(x.get("bldg_sqft") or 0, u * 1250)
    far_now = fa / a if fa else None
    bill_psf = x["billed"] / a
    pot = (m or {}).get("potential_hist") or 0
    reason = (m or {}).get("category") if m else "not modeled"
    if m and m.get("pilot"): reason += " / PILOT"
    if m and m.get("affordable"): reason += " / affordable"
    rows.append((x, m, far_now, bill_psf, pot, reason))
# screens: (1) built-out but bill < 35% of current potential; (2) not modeled; (3) low-intensity in high-intensity places
s1 = [r for r in rows if r[1] and r[4] > 0 and r[0]["billed"] / r[4] < 0.35 and r[0]["billed"] > 0]
s2 = [r for r in rows if not r[1]]
print("built out but paying <35% of potential:", len(s1))
for x, m, f, b, p, why in sorted(s1, key=lambda r: -(r[4] - r[0]["billed"]))[:40]:
    print(f"  {x['block']}-{x['lot']:7} {str(x['addr'])[:24]:24} {str(x['owner'])[:24]:24} {str(x['bldg_desc'])[:18]:18} {str(x['zone'])[:16]:16} {a_(x)} yr {x.get('yr_built')} u {x.get('units')} bill {x['billed']/1e6:.2f}M pot {p/1e6:.2f}M util {m.get('util')} | {why} | {(m.get('cap_basis') or '')[-50:]}") if False else None
def a_(x): return f"{x['area_sqft']/43560:5.1f}ac"
for x, m, f, b, p, why in sorted(s1, key=lambda r: -(r[4] - r[0]["billed"]))[:40]:
    print(f"  {x['block']}-{x['lot']:7} {str(x['addr'])[:24]:24} {str(x['owner'])[:22]:22} {str(x['bldg_desc'])[:16]:16} {str(x['zone'])[:16]:16} {a_(x)} yr {x.get('yr_built')} u {x.get('units')} bill {x['billed']/1e6:.2f} pot {p/1e6:.2f} util {m.get('util')} | {why}")
c = collections.Counter(r[5] for r in s2)
print("\nnot modeled, 20k+ sq ft:", len(s2), c.most_common(8))
