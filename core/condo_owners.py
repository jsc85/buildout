"""Condo buildings whose units have separate owners -> core/data/condo_separate_owners.json (block-lots).

The lot record of a condo building with no association on file shows one unit's owner, as if that owner held the building.
Test: the owners' mailing addresses on the tax list's unit records. When no one address gets 80% or more of the units, the lot is
listed and shown with LABEL. A building whose units all bill to one address keeps its owner (83 M.L. King Dr, 1053 West Side Ave,
316-322 Barrow St). Associations and condominium regimes keep their names. Run after a new tax list; needs data/raw."""
import collections, csv, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
LABEL = "CONDO BUILDING (UNITS OWNED SEPARATELY)"; OUT = os.path.join(HERE, "data", "condo_separate_owners.json")
ASSOC = re.compile(r"CONDO|ASSO|ASSN|COMMUNITY|HOMEOWN|HOA\b|HORIZONTAL PROP", re.I)
def load(): return set(json.load(open(OUT)))
if __name__ == "__main__":
    part = lambda s: (s.rstrip()[:5].strip().lstrip("0") or "0") + ("." + s.rstrip()[5:].strip() if s.rstrip()[5:].strip() else "")
    lots = {r["block_lot"]: r["owner"] for r in csv.DictReader(open(os.path.join(HERE, "../../share/jc_population_handoff/jc_lots.csv"), encoding="utf-8-sig"))
            if "condo unit records" in r["homes_source"]}
    units = collections.defaultdict(list)
    for l in open(os.path.join(HERE, "data", "raw", "Hudson 26 RE.txt"), encoding="latin-1"):
        if not l.startswith("0906") or not l[22:33].strip() or re.search("COMMON|PARK|STOR", l[83:98]): continue
        k = part(l[4:13]) + "-" + part(l[13:22])
        if k in lots: units[k].append(re.sub(r"\W+", " ", l[210:235].strip() + " " + l[260:265]))
    out = sorted(k for k, o in lots.items() if not (ASSOC.search(o) and o != LABEL) and len(units[k]) > 1
                 and collections.Counter(units[k]).most_common(1)[0][1] < .8 * len(units[k]))
    json.dump(out, open(OUT, "w"), indent=0); print("condo buildings with separately owned units and no association on record:", len(out))
