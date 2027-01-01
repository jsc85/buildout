"""Successor lots (Oct 2026 tax audit). Some mapped parcels were split or merged after the lot map was drawn: the
2026 MOD IV roll no longer has them and bills the land under new lot numbers that have no shape on the map. For the
sets matched with confidence (same block, same base lot or same address), the mapped lot carries the sum of its
successors' 2026 bills (MOD IV net value x 2.657%). Idempotent: run after pilot/flag.py, before model.py."""
import json
import sys as _s; _s.path.insert(0, "core"); from params import P
RATE = P["tax_rate_2026"]
SUCC = {
    ("11603", "47.02"): ["11603-47.03", "11603-47.04"],   # 396 Marin Blvd -> 100 Provost St parking + 396 Marin retail
    ("14205", "10.01"): ["14205-10.02"],                  # 177 Grand St
    ("7904", "2"):      ["7904-1.03"],                    # 25 Van Reipen Ave (new 3-story CMU building)
    ("11603", "2"):     ["11603-2.02", "11603-2.03"],     # 145 Gangemi Dr (bank pad + planter)
}
# 2026 MOD IV net taxable values of the successor lots (from modiv/jc_modiv.json, embedded so the package runs without it)
NET = {"11603-47.03": 6048900, "11603-47.04": 36000000, "14205-10.02": 28107200, "7904-1.03": 37848200, "11603-2.02": 13800, "11603-2.03": 4817800}
L = json.load(open("lots_joined.json"))
n = 0
for x in L:
    k = (x["block"], x["lot"])
    if k in SUCC:
        new = round(sum(NET[s] for s in SUCC[k]) * RATE, 2)
        x.setdefault("billed_lotmap", x["billed"]); x["billed"] = new; x["bill_successors"] = SUCC[k]; n += 1
json.dump(L, open("lots_joined.json", "w"))
print("successor bills applied", n)
