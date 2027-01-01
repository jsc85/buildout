#!/usr/bin/env bash
# Rebuild the Jersey City buildout-gap model from the input data in this folder.
# Steps 1-6 build the lot table; 7-8 export it and need the neighborhood and ward outlines in core/out (from the
# revaluation model; a copy is included). "./run_all.sh lots" stops after step 6; "./run_all.sh export" runs only 7-8.
# Requires Python 3.9+ with numpy, scipy, matplotlib and openpyxl:  pip install numpy scipy matplotlib openpyxl
set -euo pipefail
cd "$(dirname "$0")"
MODE="${1:-all}"     # all | lots (steps 1-6) | export (steps 7-8)
if [ "$MODE" != "export" ]; then
echo "0/8 walking distances to stations (skip: walk_dist.json is included)"
echo "1/8 joining lots to zones and historic districts";  python3 join.py >/dev/null; rm -f lots_joined_centroid.json; python3 join_area.py >/dev/null
python3 -c "import json; json.dump({f'{x[\"block\"]}-{x[\"lot\"]}': x[\"zone\"] for x in json.load(open('lots_joined.json')) if x.get('redev')}, open('lot_plan.json', 'w'))"   # every lot's redevelopment plan, for the register
echo "2/8 flagging PILOT / urban-renewal lots";           python3 pilot/flag.py
echo "2b/8 successor-lot bills (split/merged parcels)";       python3 bill_fix.py
echo "3/8 base-zone model";                               python3 model.py >/dev/null; cp model.json model_v1.json
echo "4/8 redevelopment-plan rules, density, PILOT deals"; python3 apply_plans.py > logs_apply_plans.txt; tail -2 logs_apply_plans.txt
echo "5/8 backyard-cottage (ADU) side estimate";           python3 adu.py > logs_adu.txt; tail -1 logs_adu.txt
echo "6/8 rezoning upside";                               python3 rezoning.py > logs_rezoning.txt; head -1 logs_rezoning.txt
echo "6b/8 Palisades cliff / overlay proxy";                python3 cliff.py
python3 core/publish.py buildout                         # share model.json, lots.geojson, pilot_lots.json with the other models (core/out)
fi
[ "$MODE" = "lots" ] && exit 0                            # the full repository's run_all.sh runs the revaluation model here
echo "7/8 exporting jc_tax_potential_lots.csv";           python3 build_data.py > logs_build.txt; tail -1 logs_build.txt
python3 build_page.py
echo "8/8 summary";                                       python3 jc_revenue_model.py --top 5
