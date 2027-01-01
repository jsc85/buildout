#!/usr/bin/env python3
"""
Jersey City Buildout Gap: revenue model
=======================================

Reads the lot-level output of the buildout model (jc_tax_potential_lots.csv) and
quantifies how much more property tax / PILOT revenue Jersey City's lots could
generate, under current zoning and under a plausible rezoning, then turns the
build-out totals into annual revenue scenarios (total and the city's own share).

Standard library only (Python 3.8+). Usage:

    python3 jc_revenue_model.py                          # summary of both views
    python3 jc_revenue_model.py --ward E                 # one ward
    python3 jc_revenue_model.py --view rz --top 25       # top rezoning sites
    python3 jc_revenue_model.py --zone "Journal Square 2060"
    python3 jc_revenue_model.py --include-public         # count hidden public land too
    python3 jc_revenue_model.py --pilot-share 0.25 --pilot-ratio 0.40
    python3 jc_revenue_model.py --export sites.csv       # write the filtered sites

All money figures are dollars per year at 2026 tax rates, at full build-out.
See README.md for the method and assumptions behind each lot's numbers.
"""
import argparse, csv, collections, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "core"))
from params import P as _P   # shared constants

# ---------------------------------------------------------------- revenue assumptions (editable)
DEFAULTS = dict(
    # Share of regular property taxes Jersey City keeps (rest goes to schools and the county): the shared constant in
    # core/params.json (0.860 of 2.335 = 36.8%; the Canal Crossing Phase 1 fiscal sheet gives 36.9%).
    city_share_regular=_P["city_share_regular"],
    # Share of a PILOT payment the city keeps: Canal Crossing Phase 1, $1.85M of $1.95M = 95%.
    city_share_pilot=0.95,
    # For large projects not already modeled with a PILOT: share expected to get one, and the PILOT
    # as a share of regular taxes. 0.57 = Canal Crossing Phase 1 ($1.95M stabilized for 508 homes,
    # ~20% affordable) vs. regular taxes on the same homes. New PILOTs have become rare outside
    # projects with large affordable components, hence a modest default share.
    pilot_share=0.15,
    pilot_ratio=0.57,
    # A "large project" (PILOT-eligible) is one whose potential tax is at least this much (~30 homes).
    large_project_tax=30 * 8000,
    # Build-out scenarios: share of each category's gap that actually gets built.
    scenarios={
        "Full build-out": {"vacant / parking": 1.00, "underbuilt": 1.00, "built out / recent": 1.00},
        "Conservative": {"vacant / parking": 0.40, "underbuilt": 0.10, "built out / recent": 0.10},
        "Very conservative": {"vacant / parking": 0.20, "underbuilt": 0.05, "built out / recent": 0.05},
    },
)
TOTAL_BILLED_2026 = 1_367_678_430   # all 2026 lot bills in the source data (not just modeled lots)
HERE = os.path.dirname(os.path.abspath(__file__))


def num(v):
    try:
        return float(v) if v not in ("", None) else 0.0
    except ValueError:
        return 0.0


def flag(v):
    return str(v).strip().lower() in ("true", "1", "yes")


def load(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def site_value(r, view, historic_cap=True, bonus=False):
    """The lot's untapped tax for the chosen view (0 if the lot isn't a candidate in that view)."""
    if view == "rz":
        return num(r["rz_upside"])
    if r["category"] == "built out / recent":
        return 0.0
    return num(r["gap_bonus"]) if bonus else num(r["gap_hist"] if historic_cap else r["gap"])


def selected(r, view, include_public, include_leased=False):
    if r.get("excluded_public") not in (None, "", "None"):
        return False
    if flag(r.get("leased_retail")) and not include_leased:
        return False            # large retail under 20+ year leases (values already discounted in the CSV)
    hidden = flag(r.get("public_hidden"))
    if view == "rz":
        return include_public or not hidden or flag(r.get("rz_featured"))
    return include_public or not hidden


def fmt(v):
    a = abs(v)
    return f"${v / 1e9:,.2f}B" if a >= 1e9 else f"${v / 1e6:,.1f}M" if a >= 1e6 else f"${v / 1e3:,.0f}K"


def revenue(rows, view, p, values):
    """Annual revenue scenarios: total and the city's share, splitting regular taxes from PILOTs."""
    out = {}
    for name, take in p["scenarios"].items():
        tot = city = 0.0
        for r, v in zip(rows, values):
            if v <= 0:
                continue
            v *= take.get(r["category"], 1.0) if view == "cur" else take.get("vacant / parking" if flag(r.get("rz_vacant")) else "underbuilt", 1.0)
            if flag(r.get("pilot_assumed")):                 # already valued as a PILOT (known/assumed deal)
                tot += v; city += v * p["city_share_pilot"]; continue
            pot = num(r["rz_potential"]) if view == "rz" else num(r["potential_hist"])
            if pot >= p["large_project_tax"]:
                reg = v * (1 - p["pilot_share"]); pil = v * p["pilot_share"] * p["pilot_ratio"]
                tot += reg + pil; city += reg * p["city_share_regular"] + pil * p["city_share_pilot"]
            else:
                tot += v; city += v * p["city_share_regular"]
        out[name] = (tot, city)
    return out


def table(title, rows, cols):
    print(f"\n{title}")
    w = [max(len(str(c)), *(len(str(r[i])) for r in rows)) for i, c in enumerate(cols)] if rows else [len(c) for c in cols]
    print("  " + "  ".join(str(c).ljust(w[i]) if i == 0 else str(c).rjust(w[i]) for i, c in enumerate(cols)))
    for r in rows:
        print("  " + "  ".join(str(x).ljust(w[i]) if i == 0 else str(x).rjust(w[i]) for i, x in enumerate(r)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=os.path.join(HERE, "jc_tax_potential_lots.csv"))
    ap.add_argument("--view", choices=["cur", "rz", "both"], default="both", help="current zoning, rezoning upside, or both")
    ap.add_argument("--ward", help="ward letter A-F")
    ap.add_argument("--zone", help="zone or redevelopment plan name (exact)")
    ap.add_argument("--include-public", action="store_true", help="include public / tax-exempt land normally hidden")
    ap.add_argument("--exclude-leased-retail", action="store_true",
                    help="leave out large retail under 20+ year leases (counted by default, discounted x0.46 for a 20-year delay at 4%%)")
    ap.add_argument("--no-historic-cap", action="store_true", help="ignore the historic-district height cap")
    ap.add_argument("--bonus", action="store_true", help="include redevelopment-plan bonuses (current-zoning view)")
    ap.add_argument("--top", type=int, default=10, help="number of top sites to list")
    ap.add_argument("--pilot-share", type=float, default=DEFAULTS["pilot_share"])
    ap.add_argument("--pilot-ratio", type=float, default=DEFAULTS["pilot_ratio"])
    ap.add_argument("--city-share-regular", type=float, default=DEFAULTS["city_share_regular"])
    ap.add_argument("--city-share-pilot", type=float, default=DEFAULTS["city_share_pilot"])
    ap.add_argument("--export", help="write the selected sites (with their values) to this CSV")
    a = ap.parse_args()
    if not os.path.exists(a.csv):
        sys.exit(f"Can't find {a.csv}. Put jc_tax_potential_lots.csv next to this script or pass --csv.")
    p = dict(DEFAULTS, pilot_share=a.pilot_share, pilot_ratio=a.pilot_ratio,
             city_share_regular=a.city_share_regular, city_share_pilot=a.city_share_pilot)
    data = load(a.csv)
    billed_total = TOTAL_BILLED_2026
    views = ["cur", "rz"] if a.view == "both" else [a.view]
    print(f"Jersey City Buildout Gap: {len(data):,} modeled lots; 2026 bills total {fmt(billed_total)}")
    filt = []
    if a.ward: filt.append(f"Ward {a.ward.upper()}")
    if a.zone: filt.append(a.zone)
    if a.include_public: filt.append("including hidden public land")
    if filt: print("Filters: " + ", ".join(filt))
    export = []
    for view in views:
        label = "CURRENT ZONING (untapped tax under today's rules)" if view == "cur" else "REZONING UPSIDE (beyond current zoning)"
        rows, vals = [], []
        for r in data:
            if a.ward and r.get("ward_map") != f"Ward {a.ward.upper()}": continue
            if a.zone and r["zone"] != a.zone: continue
            if not selected(r, view, a.include_public, not a.exclude_leased_retail): continue
            v = site_value(r, view, not a.no_historic_cap, a.bonus)
            if v > 0:
                rows.append(r); vals.append(v)
        tot = sum(vals)
        vac = sum(v for r, v in zip(rows, vals) if (r["category"] == "vacant / parking" if view == "cur" else flag(r.get("rz_vacant"))))
        print("\n" + "=" * 78 + f"\n{label}\n" + "=" * 78)
        print(f"  {fmt(tot)} a year across {len(rows):,} sites ({tot / billed_total:.0%} of 2026 bills); "
              f"{vac / tot if tot else 0:.0%} on vacant or parking lots")
        by = collections.defaultdict(lambda: [0, 0.0])
        for r, v in zip(rows, vals):
            by[r.get("ward_map") or "?"][0] += 1; by[r.get("ward_map") or "?"][1] += v
        table("By ward", [(k, f"{n:,}", fmt(s)) for k, (n, s) in sorted(by.items())], ["Ward", "Sites", "Per year"])
        bz = collections.defaultdict(lambda: [0, 0.0])
        for r, v in zip(rows, vals):
            bz[r["zone"]][0] += 1; bz[r["zone"]][1] += v
        table("Top zones / plans", [(k[:34], f"{n:,}", fmt(s)) for k, (n, s) in sorted(bz.items(), key=lambda kv: -kv[1][1])[:12]],
              ["Zone or plan", "Sites", "Per year"])
        top = sorted(zip(rows, vals), key=lambda t: -t[1])[: a.top]
        table(f"Top {a.top} sites", [((r["addr"] or f"Block {r['block']} lot {r['lot']}")[:30], r["zone"][:22], f"{num(r['area_sqft']) / 43560:.2f} ac",
                                       fmt(v), (r.get("always_shown") or ("PILOT" if flag(r.get("pilot_assumed")) else ""))[:28]) for r, v in top],
              ["Site", "Zone", "Size", "Per year", "Note"])
        rev = revenue(rows, view, p, vals)
        table("Annual revenue scenarios (total / city's own share)",
              [(k, fmt(t), fmt(c)) for k, (t, c) in rev.items()], ["Scenario", "Total", "City keeps"])
        print(f"  assumptions: {p['pilot_share']:.0%} of large projects get a PILOT at {p['pilot_ratio']:.0%} of regular taxes; "
              f"city keeps {p['city_share_regular']:.1%} of regular taxes and {p['city_share_pilot']:.0%} of PILOTs; "
              f"lots already modeled with a known/assumed PILOT count at face value")
        for r, v in zip(rows, vals):
            export.append(dict(view=view, block=r["block"], lot=r["lot"], addr=r["addr"], owner=r["owner"], ward=r.get("ward_map"),
                               zone=r["zone"], category=r["category"], acres=round(num(r["area_sqft"]) / 43560, 3),
                               billed_2026=round(num(r["billed"])), value_per_year=round(v),
                               basis=(r["rz_basis"] if view == "rz" else r["cap_basis"])))
    if a.export:
        with open(a.export, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(export[0].keys()) if export else ["view"])
            w.writeheader(); w.writerows(export)
        print(f"\nWrote {len(export):,} rows to {a.export}")


if __name__ == "__main__":
    main()
