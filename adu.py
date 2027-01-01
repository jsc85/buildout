"""Backyard cottage (ADU) potential on low-rise residential lots.

Jersey City allows one ADU in an accessory building per lot in RH-1, RH-2, R-1 and R-2
(up to 2 stories / 18 ft; Ord. 23-103, 2023). For each built lot with 1-3 homes in those zones:
  ADU floor area = 2 stories x min(400 sf, 16% of lot area)
  ADU tax        = floor area x neighborhood tax per sq ft of new floor space
Adds `adu_tax` to model.json records (or creates records for lots not otherwise modeled)."""
import json, statistics as st, collections, re

lots = json.load(open("lots_joined.json"))
model = json.load(open("model.json"))
P = json.load(open("model_params.json"))
abated_cut = P["abated_cut"]

def rate_of(x):
    s, a = x.get("stories"), x["area_sqft"]
    return x["billed"] / (a * s) if s and a and a >= 500 and x["billed"] > 0 else None

fs = collections.defaultdict(list); allf = []
for x in lots:
    rt = rate_of(x)
    if rt is not None and (x.get("yr_built") or 0) >= 1995 and rt < abated_cut:
        continue
    b = x.get("bldg_sqft")
    if (x.get("yr_built") or 0) >= 2000 and b and b > 2000 and x["billed"] > 0 and x.get("stories"):
        v = x["billed"] / b; fs[x.get("hood")].append(v); fs["w:" + str(x.get("ward"))].append(v); allf.append(v)
fm = {k: st.median(v) for k, v in fs.items() if len(v) >= 8}
fcity = st.median(allf)
def frate(x):
    return fm.get(x.get("hood")) or fm.get("w:" + str(x.get("ward"))) or fcity

ADU_ZONES = {"RH-1", "RH-2", "R-1", "R-2"}
VAC = re.compile(r"(^|[^H])VAC(ANT|\.|\s)|PARKING|PAVED", re.I)
by_key = {(m["block"], m["lot"]): m for m in model}
n = 0; tot = 0.0; n_hist = 0
for x in lots:
    if x["zone"] not in ADU_ZONES:
        continue
    d = (x.get("bldg_desc") or "")
    u = x.get("units") or 0
    if VAC.search(d) or d.upper() == "COMMON AREA" or "CONDO" in (x.get("owner") or "").upper():
        continue
    if not (1 <= u <= 3) or x["area_sqft"] < 1500 or x["billed"] <= 0:
        continue
    fa = 2 * min(400.0, 0.16 * x["area_sqft"])
    tax = fa * frate(x)
    m = by_key.get((x["block"], x["lot"]))
    if m is not None:
        m["adu_sqft"] = round(fa); m["adu_tax"] = round(tax)
    n += 1; tot += tax; n_hist += bool(x.get("historic"))
json.dump(model, open("model.json", "w"))
P["adu"] = {"eligible_lots": n, "total_tax_all": round(tot), "in_historic": n_hist, "floor_rate_city": fcity}
json.dump(P, open("model_params.json", "w"), indent=1, default=str)
print(f"ADU-eligible lots {n:,} (in historic districts {n_hist}); full uptake ${tot/1e6:.1f}M/yr; "
      f"5% ${0.05*tot/1e6:.1f}M, 10% ${0.10*tot/1e6:.1f}M; median per lot ${st.median([m['adu_tax'] for m in model if 'adu_tax' in m]):,.0f}")
