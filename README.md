> **About this copy.** Private owners' and applicants' names and mailing addresses are replaced with codes (`OWNER 1A2B3C4D`, `MAIL 1A2B3C4D`). Companies and public bodies keep their names.
> A rebuild from this copy differs from the published map on about 130 of 35,700 lots (0.07% of the total gap), because a few rules read owner names. The Zoning Board agendas (`zoning_board/agendas_txt/`) are left out because they name individuals; download them from the city with `zoning_board/get_zoning_board.py`. The parsed cases are included.

# Jersey City Buildout Gap model

Estimates how much more property tax (or PILOT revenue) each lot in Jersey City could generate:

- **Current zoning:** if built to what its zoning or redevelopment plan allows today.
- **Rezoning upside:** the extra a plausible transit- and market-based rezoning would add beyond that.

Past changes and their effects are in `CHANGELOG.md`.

Full build-out totals (2026 dollars, per year):

| View | Total | Sites |
|---|---|---|
| Current zoning | **$408.5M** | 5,459 |
| Rezoning upside | **$328.7M** | 1,986 |

These include Redevelopment Agency and selected NJ Transit and public lots, which are shown with private sites. Rail land and city facilities are excluded. Other public and tax-exempt land is hidden unless you pass `--include-public`.

## Quick start

**Just the numbers (no installs).** `jc_revenue_model.py` reads the lot-level results in `jc_tax_potential_lots.csv` and uses only the Python standard library.

```
python3 jc_revenue_model.py                         # both views: totals, wards, zones, top sites, revenue scenarios
python3 jc_revenue_model.py --ward C --view rz      # one ward, rezoning view
python3 jc_revenue_model.py --zone "Journal Square 2060" --top 20
python3 jc_revenue_model.py --include-public        # add hidden public / tax-exempt land
python3 jc_revenue_model.py --pilot-share 0.3 --pilot-ratio 0.4   # change revenue assumptions
python3 jc_revenue_model.py --export sites.csv      # write the selected sites with their basis
```

**Rebuild everything from the source data.** You need Python 3.9+ with `numpy scipy matplotlib openpyxl`. Then run:

```
pip install numpy scipy matplotlib openpyxl
./run_all.sh        # about a minute; regenerates jc_tax_potential_lots.csv and prints the summary
```

## Owner names

Companies and public bodies are named; private individuals are not. The page shows "Private owner (name not shown)". In the standalone package a private name or mailing address is replaced with a code that is the same on every lot that person owns (`core/owner_names.py`, `core/redact.py`). The published results come from the full tax list. Rebuilding from the package gives the same results to within about 0.3%, because a few owner tests read names.

## Pipeline

| Step | Script | What it does |
|---|---|---|
| 0 | `walk.py` | Walking distance along streets (plus parking lots, plazas and station lots) from every lot to the nearest PATH and light-rail station; writes `walk_dist.json`. |
| 1 | `join.py`, `join_area.py` | Assigns each tax lot (`lots.geojson`, 2026 bills from jct.rbw.sh) to the zone, redevelopment plan and historic district covering most of its area. |
| 2 | `pilot/flag.py` | Flags PILOT / urban-renewal lots from the city's 2025 PILOT list (`pilot/pilots.xlsx`). It matches by owner name and by addresses in project names, then runs the shared address matcher (`core/address/match_address.py`) on list entries still unmatched. It accepts a match only when it is exact, the street suffix agrees, and the lot has a PILOT or abated part; this added 70 Columbus Dr (13003-1). The others are in `pilot/address_candidates.csv`. |
| 3 | `model.py` | Base-zone model. It derives the tax rate per sq ft of land per story from buildings built since 2000 (neighborhood → ward → city medians, excluding abated/PILOT lots). It then sets each lot's height cap and historic-district cap and classifies lots as vacant / underbuilt / built out. |
| 4 | `apply_plans.py` | Applies redevelopment-plan rules (`plan_rules.json`, transcribed from 33 plan documents) and tower valuation per apartment (from nearby peer towers via `peer_rate.py`, ward median as fallback). It also applies: large-lot coverage and street netting, base-zone density limits, affordable set-asides, Canal Crossing and Bayfront block-by-block home counts, and known PILOT deals. It also handles PILOT, affordable housing and recent-construction exclusions. |
| 5 | `adu.py` | Side estimate for backyard cottages. This is not in the totals. |
| 6 | `rezoning.py` | Rezoning benchmark. It uses the higher of a transit-based floor-area ratio and what recent nearby buildings pay per sq ft of land, applies the inclusionary set-aside by census-tract tier and the screens below, and handles public-land deals. |
| 7 | `build_data.py` | Exports `jc_tax_potential_lots.csv`, one row per modeled lot with every input and result, and `page_data.json` for the web map. Lot wards (`ward_map`, used for the map's ward filter and `--ward`) and the ward outlines are shared with the revaluation map: each parcel's own ward on the city parcel map, with large parcels split along the ward map's line (`core/ward_grid.py`; outlines from the revaluation model, `core/out/shapes.json`). Each lot's tax status from the shared building register (`core/out/buildings.csv`) is in the `tax_status` and `tax_status_reason` columns, the same status the revaluation and rent-control models use. The base model's own ward medians still use the tax data's ward field. |
| 7b | `build_page.py` | Assembles the map page `jc-buildout-gap.html` from `page_head.html`, `page_body.html`, `page_data.json` and `page_script.js`. |
| — | `jc_revenue_model.py` | Totals, breakdowns and revenue scenarios. |

`core/` is the shared core of all three MAYNARD models (see `core/README.md`): constants (`core/params.json`), the ward grid, the approved-but-not-started test (`core/approved.py`), the MOD IV extract (`core/data/modiv_lots.json`), the building register, and the files the models share. After step 6, `run_all.sh` publishes this model's lot table (`model.json`, `lots.geojson`, `pilot_lots.json`) to `core/out/`; step 7 reads the revaluation model's neighborhoods and outlines from there. `./run_all.sh lots` runs steps 1–6 only and `./run_all.sh export` steps 7–8.

`extras/` holds the one-off scripts that produced derived inputs. They need the plan PDFs, which aren't included because of size:
- `blockgeo.py` and `block_fit.py` georeferenced the Canal Crossing / Bayfront block maps.
- `corner_fit.py` handled Journal Square corner bonuses.
- `izo/tiers.py` read the city's inclusionary-zoning tier map.

## Key assumptions

**Tax rates**
- New buildings are valued at the 2026 bill per sq ft of land per story of buildings built since 2000 in the same neighborhood. Rates fall back to the ward, then the city.
- Tower-scale floor area (150,000 sq ft or more) is valued at the ward median tax per apartment in 10+ story buildings, at 1,000 gross sq ft per apartment. Wards A and B have too few new towers, so they use the ward median tax per home in new 20+ home buildings ($7,105 and $5,253).
- **Nearby peers first** (`peer_rate.py`): where at least 3 such towers stand within 1,200 m, a site uses their weighted median instead of the ward median, weighting by distance and by how close each tower's walk to PATH is to the site's (e.g. about $7,100 in Liberty Harbor North, $12,200–13,300 on the Newport waterfront). Newport's smaller lots use the same rate. The ward figures above are the fallback, mostly in Ward B and the West Side. Zoning still sets the number of homes. Plan unit counts at tower scale (150+ homes on a lot, e.g. Grand Jersey's block counts) use the same rate. Set `PEER_ALL=0` to limit this to Newport.

**Limits on what can be built**
- **Zoning caps:** base-zone story limits and density limits come from the Land Development Ordinance (2022–23 amendments). Plan rules come from each plan's text.
- **Historic districts:** built lots are capped at the district's median height and vacant lots at its 75th percentile.
- **Large lots:** from 1 acre, building coverage is 65%. From 2 acres, land is netted for streets and open space, down to 60% buildable at 5 acres. Gross floor-area ratios (e.g., Liberty Harbor North) are not netted again.

**Affordable housing**
- Affordable units are assessed at about 50% of market tax and workforce units at about 80%.
- Current zoning applies only the set-asides plans require. Journal Square 2060's set-aside is offset by its floor-area bonus.
- Rezoned sites use Ch. 187 tiers: 15% in upper-income tracts and 10% elsewhere.

**District-wide caps and commercial demand**
- Where a plan caps homes across a whole district, candidate lots share the district's remaining capacity (cap minus homes already built, with condo buildings estimated at one unit per $20K of bill), in proportion to what each lot could hold alone. This applies to Newport, Harsimus Cove Station, Colgate, and Morris Canal's block 17503 and Berry Lane Park overlay (`POOLS` in `apply_plans.py`).
- Commercial-only districts show no gap, on the assumption that there is no demand for new commercial space.

**Known PILOT deals**
- **Urban-renewal owners:** lots owned by an "Urban Renewal" / "U.R." entity (formed in New Jersey to receive a long-term tax exemption) are valued as PILOTs at 57% of regular taxes.
- **Canal Crossing Phase 1** (1A 850–870 and 1B 874–902 Garfield Ave): 508 homes with a stabilized PILOT of $1.95M a year. The city keeps $1.85M (95%), and the 30-year city total is $87.8M. That works out to about $3,840 per home, which is applied to the rest of Canal Crossing.
- **Bayfront I:** its first building has a 30-year PILOT and 35% affordable housing at 50–60% of area median income. All phases are valued at about $3,450 per home.
- **County Plaza:** the county's plan of about 700 homes, 30% affordable, about 1,700 parking spaces and some parkland, valued at about $3,730 per home. The offices at 257 Cornelison Ave (12404-1) stay, so the homes are spread over the county's six other lots (10901-70, -72, -78, 12305-1, -2, 12403-6). The study's own list of 11 parcels isn't public. Reports differ: 634 homes (150 affordable), about 700 (some reports say 200+ affordable, one says all income-restricted), and more than 1,000 mixed-income (Oct 2026).
- **180 Baldwin Ave is not part of County Plaza** (10901-65.01 and -67.01). It is privately owned by 180 Baldwin Avenue, LLC since 2013 and counted under current zoning at 2,088 homes (P2024-0134, preliminary approval Nov 25, 2025; final approval still needed). Its tax bills go to Argent Ventures at 551 Fifth Ave, so it is phased with that group's Grand Jersey lots. Every county record ties the LLC to Argent Ventures; Jersey Digs calls it a subsidiary of Dvora and Shuster Management, and a private stake or contract would not have to be recorded. If 180 Baldwin were a separate holding, the Grand Jersey lots would start sooner and the current-zoning gap would be a few million dollars a year higher.
- **NJ Transit lots:** 20% affordable and a PILOT at about 57% of regular taxes.
- **Liberty State Park park-and-ride** (15802-3, -4, -6, -22, -24): 20% affordable and 10% workforce homes (NJ Transit's Nov 5, 2026 request for proposals), a quarter of the floor area kept as parking, and the same PILOT. No current-zoning gap until the Transit Village rules are written.

**Palisades cliff**
- Lots at least 10% inside the Palisades Preservation Overlay District (LDO § 345-60.1; polygon from the city's Interactive Zoning Map, `ppod/ppod.geojson`) are discounted (`cliff.py`):
  - x0.8 for the overlay's height limit near the cliff, setbacks and geotechnical review;
  - x0.5 for lots on the cliff face itself;
  - x0.25 on the face when the lot is also under 5,000 sq ft or irregular.
- The cliff face is located with a line traced along the cliff-top streets.

**Lot shape and assembly (`viability.py`, applied in `build_data.py`)**
- Any building needs at least 1,500 sq ft and 15 ft in the lot's narrow dimension. A tower needs 10,000 sq ft and 60 ft.
- If a lot falls short, the model looks for adjacent lots that could be combined with it:
  - lots owned by the same owner, at any distance;
  - otherwise, candidate lots or older low-rise lots within two rings of neighbors.
- Value by outcome:
  - Works on its own, or combined with the same owner's lots: full value.
  - Works only with other owners' lots: x0.75 for assembly cost and holdouts.
  - Tower-valued but can't reach tower size even combined: x0.4 (mid-rise).
  - Can't hold a building even combined: zero.
- Each lot's status is in the CSV's `viability` column and in `viability.json`.
- Some tax lots are stored as several separate pieces, e.g. a main parcel plus thin remnants across a realigned street. Pieces under 1,500 sq ft or under 15 ft wide are left off the map, and the lot's value is scaled to its buildable share (14 lots; 3 change in value).

**Land banking and phased plans (`land_bank.json`, applied in `build_data.py`)**
- Large single-owner holdings and phased master plans are built a phase at a time. Holdings are grouped by owner name or by the owner's mailing address in MOD IV, which links different LLC names (`mail_keys` in `land_bank.json`). The address is matched on its standardized form (`core/out/mailing_keys.json`, from `core/mailing.py`): "40 W. 57TH ST.,#23FL.", "40 W 57TH ST FL 23" and "40 WEST 57TH ST" are one key, `40 W 57TH ST|10019`. Each holding is scheduled at its area's historical pace: homes a year in 50+ home buildings completed 2010–2025, from the tax data. Sites go in order: approved phases first, then vacant and parking lots, then the highest value per sq ft. Each lot is discounted at 4% a year to its expected start plus half its own build time.
- **LeFrak (Newport and Jersey Ave; 40 W 57th St):** about 70 homes a year.
- **Liberty Harbor Holding group (345 Tenth St; Liberty Harbor North plus scattered lots):** about 140 a year, which includes parcels it sold to other developers.
- **551 Fifth Ave group (Grand Jersey, Journal Square):** about 140 a year.
- **One Penn Plaza group (95 and 107 Morgan St, Powerhouse):** Powerhouse pace, about 55 a year.
- **Canal Crossing and Bayfront I:** both at the Liberty Harbor North pace (`uniform` in `land_bank.json`). The order of blocks isn't known, so the remaining homes are spread evenly over the build-out (about 49 and 43 years) and every lot gets the program-wide average discount (x0.45 for Bayfront, x0.48 for Canal Crossing). Canal Crossing's approved Phase 1 starts now. Current zoning: Canal Crossing about $11M a year, Bayfront about $10M.
- **Route 440–Culver:** about 160 homes a year (`pace` in `land_bank.json`). About 800 homes were delivered 2021–2025 at 400 Claremont, 74 Pollock, 187 Culver and 1 Mallory. The remaining homes (about 6,700, including Westview's 3,079) are spread evenly over about 42 years (x0.49). Current zoning: about $15M a year.
- **Very large single sites** (more than 700 homes, not otherwise phased, leased or under a known PILOT): treated as towers of about 450 homes, one starting every 3 years. Each tower is discounted at 4% a year to its start. Rezoning homes come after the current-zoning towers. Examples: 310 Washington St x0.87, Avalon Cove x0.81, 111 First St x0.90.
- **Downtown demand limit (north of the Turnpike Extension):** current-zoning capacity in Newport, Harsimus Cove, Exchange Place, Powerhouse, Paulus Hook, Hamilton Park, the Jersey Ave plans and the Holland Tunnel area is about 25,100 homes, counting occupied lots at their realization share. The area built about 760 homes a year in 2020–2025, its strongest stretch. The limit is 1,211 a year: 760 raised in proportion to the citywide cap on homes finished a year (3,200 to 5,100, middle scenario). At that pace the capacity takes about 21 years, so every lot there counts at the average discount (x0.68), replacing owner and site phasing (`DT_PACE` in `build_data.py`). Rezoning upside is left as a capacity figure, not a forecast.
- **Block home counts:** each plan block's homes are split by area among all the lots it covers. Homes on lots already approved or under construction (e.g. Bayfront's first phase on Stegman Blvd) stay there instead of moving to neighboring lots.
- Leased retail is not rescheduled, since it is already delayed 20 years. No shared mailing addresses turned up among the Exchange Place North sites. Add a holder to `land_bank.json` if common ownership is known.

**Occupied buildings (realization shares, `build_data.py`)**
- Occupied buildings count at a share of their gap. The share depends on the improvement-to-land assessed value ratio (I/L) from the 2026 MOD IV tax list (`core/data/modiv_lots.json`).
- **Non-residential:**

  | Building worth (× its land) | Share counted |
  |---|---|
  | under 0.5 | 100% |
  | 0.5–1 | 75% |
  | 1–2 | 50% |
  | 2–4 | 35% |
  | over 4 | 25% |

- **Occupied homes and small apartment buildings:**

  | Building worth (× its land) | Share counted |
  |---|---|
  | under 0.5 | 70% |
  | 0.5–1 | 45% |
  | 1–2 | 30% |
  | over 2 | 15% |

  These average about 35% across the 2,600 underbuilt 1–4 family lots. That matches the turnover estimate: since 2015, about 57 small-lot buildings a year have gone up against about 22,700 older small homes.
- Lots missing from MOD IV fall back to a simple rule: homes at 35%, non-residential by height.
- Operating hospitals are left out. Christ Hospital (176 Palisade Ave), closed since March 14, 2026, is counted in full as a senior-housing site under the Medical zone (`CLOSED_HOSPITALS` in `build_data.py`); the city has said it may seek eminent domain to reopen a hospital.
- Edit `COMM_TIERS` and `HOME_TIERS` to change these shares.

**Journal Square extension bonuses (bonus view)**
- Lots along the Central Avenue Extension (Block 8101) and the Homestead Place Extension (Blocks 7902–7904) may build to Zone 3 heights. This is how 15 Central Ave, 9 Homestead Pl, 26 Van Reipen Ave and 28 Cottage St reached 20–27 stories in Zone 4.

**Piers and underwater lots**
- **Newport Pier Park** (15 Park Lane South, Block 7302 Lot 5): its edge was approved as a public park in 2022 (P20-115), so it is modeled as about 100 homes on the interior at the nearby-tower rate, with no pier discount and no rezoning upside (`LOT_HOMES` in `apply_plans.py`).
- Other piers and docks count at half value and underwater lots at a quarter (set in `build_data.py`), since building over water needs marine structural work and tightly limited waterfront permits.

**Leased retail**
- Large retail (`leased_retail.json`: the Newport Centre mall and garages, big-box centers north of the Holland Tunnel, the BJ's center at 396 Marin Blvd, Hudson Mall and other large shopping centers; 400 Marin Blvd is left out because its ShopRite closed and moved to 99 Provost St) is assumed to be under 20+ year leases. Its value is discounted to today's terms: redevelopment starts in 20 years, discounted at 4% a year (x0.46; set in `build_data.py`). Pass `--exclude-leased-retail` to leave these sites out.

**Excluded**
- Parks and open space: park, playground, open-space, pool and tennis-court lots, private parks, and plan park districts (e.g., the Berry Lane Park overlay).
- Condos and co-ops.
- Occupied dense apartment buildings (50+ homes at 100+ per acre) and existing 10+ story towers, plus garages serving an apartment complex (audit screens in `build_data.py`). Exceptions: Avalon Cove (444 Washington Blvd) is kept; 1 Harborside Place counts only the plan's 4-story additions.
- Buildings built since 2000. The exception is 1–2 story non-residential uses built 2000–2015 that use under 30% of their allowance.
- Projects under construction: the tax list's codes, plus every project the schedule lists as under construction (`projects/under_construction.py` writes `under_construction.json`; rerun it when a project starts). On sites where only part is being built, only those homes come out: Bayfront's first phase (210), the second Urby tower at 195 Hudson St (748) and Mecca's building 1 (60).
- Abated and PILOT projects, and recent or regulated affordable housing.
- Industrial-zoned land and the industrial redevelopment plans (Greenville, Chapel Avenue, Claremont), except County Plaza's county parcels.
- The Liberty Harbor plan's Industrial District, the industrial park by Liberty State Park. The district comes from the city's redevelopment-district layer (`redev.geojson`).
- Liberty National's lots in the Residential Mixed Use district (1 Liberty Dr, 1 Liberty Ave and a Caven Point Rd parcel; about 2,006 homes allowed with the golf course) are kept only at the plan's land rate. They are 1.5 km from light rail and about 4 km from PATH, and towers there depend on better transit.
- Rail land: stations, right-of-way, and land owned by NJ Transit, Conrail, Norfolk Southern or the Port Authority/PATH, except listed lots.
- City facilities.
- **Exception:** Jersey City Medical Center's two Grand Jersey parcels (44 Aetna St rear and 353 Skinner Memorial Dr; plan blocks 7 and 8; 1,000 and 700 homes) are shown and counted. In September 2025 the council lifted their medical-use restriction ahead of a $26.75M sale, with Kushner Real Estate Group named as buyer (`featured_public.json`).
- In the rezoning view only:
  - Canal Crossing and Bayfront, as settled plans.
  - In plans substantively amended since 2022 (Powerhouse, Caven Point, Exchange Place North, Morris Canal and Journal Square 2060), lots more than 800 m from PATH.
  - Jackson Hill only within 1,750 ft of a light rail station (about 640 m walk). That is the only area its July 2026 Amendment 3 changed: it widened the transit bonus from 1,000 ft. The 2024 Amendment 2 concerned restaurant uses. The rest of the plan gets the normal test.

**Rezoning benchmark**
- Screen: lots of 5,000 sq ft or more, or smaller lots that reach 5,000 sq ft together with the same owner's adjacent lots. Adjacent means sharing an edge, with the same owner name. Each lot is still valued on its own area, and the current-zoning model's assembly test treats them as buildable together. About half of these small lots are in R-1 house districts, where one owner holds two or more side-by-side lots.
- Floor-area ratio 10 within a 400 m walk of PATH and 8 within an 800 m walk. Light rail is 6 and 4. Walking distance is measured along streets (`walk.py`), not straight-line, and averaged over each lot's area.
- Or the 75th-percentile tax per sq ft of land among buildings built since 2005 within 400 m, whichever is higher.

## Revenue scenarios (`jc_revenue_model.py`)

Full build-out values become annual revenue as follows:
- Lots already valued with a known or assumed PILOT count at face value.
- For other large projects (about 30+ homes), `--pilot-share` (default 15%) are assumed to get a PILOT at `--pilot-ratio` (default 57%, the Canal Crossing ratio) of regular taxes.
- The city keeps 36.8% of regular taxes and 95% of PILOTs: the shared constants in `core/params.json`, the same ones the rent-control model uses. 36.8% is the city's 2025 tax rate breakdown (municipal, open space and library 0.860 of the 2.335 general rate; Hudson County 2025 Abstract of Ratables); the Canal Crossing Phase 1 fiscal sheet gives 36.9% and 95%.
- **Conservative** builds 40% of the vacant/parking gap and 10% of the underbuilt gap. **Very conservative** builds 20% and 5%. These defaults are editable in `DEFAULTS`.

## Limitations

- These are build-out totals, with no timing or market absorption. New ratables also mostly lower everyone's tax rate rather than raise the city's levy.
- About 78 smaller redevelopment plans, plus the WPD and H zones, use an empirical cap: the 90th-percentile tax per sq ft of land among lots already built in the same plan.
- Flood zones, contamination and slopes are not modeled.
- PILOT and affordable-housing matching is name-based and may miss some projects.
- Lot data, bills and building attributes come from jct.rbw.sh (2026). Zoning, plan and historic-district layers come from Jersey City GIS.

## Sources

- **Lot data:** 2026 tax bills and lot data from JC Property Taxes (jct.rbw.sh).
- **City layers:** zoning, redevelopment districts and historic districts from Jersey City's Interactive Zoning Map.
- **Rules:** redevelopment plan PDFs; the Land Development Ordinance interim user document (2022–23 amendments); and the Inclusionary Zoning Ordinance (Ch. 187) with its October 2021 tier map.
- **Assessments:** NJ MOD IV 2026 tax list for Hudson County (district 0906). It provides land and improvement values, property class, mailing address and exemption statutes. Its net values match the 2026 bills, at 2.657% for 93% of lots. Owner names are redacted in the public file. `modiv_lots.json` is parsed from it; `extras/parse_modiv.py` reads the raw file.
- **PILOTs:** the city's 2025 PILOT / long-term tax exemption list, plus the Canal Crossing Phase 1 fiscal impact figures.
- **Reporting:** Hudson County View, Jersey Digs and Better Blocks NJ on the Bayfront, Canal Crossing and County Plaza deals.

## Zoning Board cases

`zoning_board/zb_parse.py` reads the Zoning Board of Adjustment agendas for 2021–2026 (city open data portal, converted to text in `zoning_board/agendas_txt/`). It writes `zoning_board/zb_cases.json` and `.csv`, with one row per case:
- case number, meeting dates, address, block and lots (matched to the 2026 tax list), zone and description;
- units and stories, read from the description;
- status.

The agendas don't record decisions, so a case counts as approved only when a later case cites its approval (extensions, amendments) or the tax list shows the project as proposed or built. Otherwise its status is "heard; outcome not in agendas" or "carried".

The results: 333 cases, 80 of them buildings of 5+ homes (about 2,700 homes), 78 of which are not in the planning board data. The cases are not yet used in the buildout gap.

## Planning Board approvals

`pb_approvals.json` holds the approvals; `apply_plans.py` applies them.

- **Already built:** an approval counts as built when the record-by-record home count (`core/out/lot_homes.json`) finds at least 80% of its homes on its lots. This catches buildings the tax roll codes only as "COMMON AREA", such as The Journal at 2-38 Journal Sq (P20-143).
- **No density cutoff.** An approval that can't physically fit its matched lots (650 sq ft a home on every floor) is still valued, and is printed as `CHECK LOTS` in `logs_apply_plans.txt`.
- **Not approved yet, so left at the zoning estimate** (`pending`): 3000 Kennedy Blvd (1,454 homes, carried to Jan 26, 2027), 506 Summit Ave (696, carried to Feb 9, 2027), 13 Bostwick Ave and 126 Logan Ave. Also left out until approved: 34-46 Van Reipen Ave (P2025-0218, 850 homes) and the 1,033-home version of 32-40 Cottage St (P2026-0119; its approved 648 homes are counted).
- **Undecided applications and agency proposals** are in the project schedule only.
- **Hand corrections** (lots, home counts, status) are in `planning_board/fixes_*.py` and `apply_pull.py`, each safe to rerun.

## Neighborhood names

`hood` uses the current lot-by-lot names (`core/out/lot_hood.json`), the ones on both maps and in the revaluation model, and the model's neighborhood tax rates are computed over those areas. The city's own parcel field, with older names and boundaries, is kept as `hood_city_field` in `lots_joined.json`.

## Rail, highway and strip land

`NOT_SITE` in `build_data.py` lists land that isn't a development site. The Liberty State Park park-and-ride is not on it, although the tax list names NJDOT as owner. 6102-3 (Grove St) and 6002-6 (Jersey Ave) stay out as rail land: a recorded flood-wall easement treats them as NJ Transit rail property (Bk 9876 Pg 265).

Not settled, still left out: 6001-37 (Hoboken Ave), 7202-3 (622 Marin Blvd) and 26102-5 (Droyers Point). NJDOT owns them, the tax list calls them vacant land, and they are wide enough to build on, but nothing found shows whether they are light rail, highway or spare land.

## Download scripts

These run on your own computer, since the city portal blocks downloads from Claude's workspace.

- `planning_board/jc_planning_agendas.py` downloads Planning Board agenda PDFs from data.jerseycitynj.gov and extracts every New Business entry into `new_business.csv` / `.json`. Needs `pip install requests pdfplumber`. Example: `python jc_planning_agendas.py --year 2026`.
- `zoning_board/get_zoning_board.py` downloads the Zoning Board agenda datasets for 2021–2026 (CSV, JSON and attached files) into a `zoning_board` folder. Needs only Python 3.
- `planning_board/data/new_business_2026_pull_2026-12-15.csv` is the 2026 Planning Board pull from Dec 15 (274 entries, meetings Jan 13 to Dec 8, 2026). It names city planners and attorneys, so it is kept in the full repository only, not in this package.
- `planning_board/apply_pull.py` applies that pull to `pb_approvals.json` (run from `buildout/`): last hearing dates, hand-checked home counts and missing cases. The pull has hearing dates and descriptions but no decisions.
