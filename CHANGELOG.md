# Buildout gap model: change log

What changed, why, and how much it moved the results. The method as it stands is in `README.md`. Figures here were right on their dates and may have been superseded.

| Date | Change | Current-zoning gap, a year |
|---|---|---:|
| Dec 23, 2026 (current) | Two copies of the data compared | $409.1M → $408.5M |
| Dec 23, 2026 | Building-changes file and county register | $408.9M → $409.1M |
| Oct 29, 2026 | Owner addresses standardized; home-count fix | $385.7M → $385.3M |

## December 2026

### Dec 31, 2026: condo owner labels; 303 First St

143 condo buildings with no association on the tax list showed one unit's owner as the building's owner in the lot tables. They now read `CONDO BUILDING (UNITS OWNED SEPARATELY)` (`core/condo_owners.py`: the units' tax bills go to different addresses). None is a site on the public page. 303 First St (43 homes) is marked finished in 2026. The gap is unchanged at $408.5M: neither was counted in it.

### Dec 29, 2026: private owners' names

The public page and the handoff files no longer show private individuals' names. Companies and public bodies keep theirs. The page says "Private owner (name not shown)", and the files carry a code that is the same on every lot one person owns, so grouping by owner gives the same results. No figure changed.

### Dec 22, 2026: right-of-way list re-checked

The Nov 24 list of rail, highway and strip land (`NOT_SITE` in `build_data.py`) had removed the Liberty State Park park-and-ride because the tax list names NJDOT as owner. It is back, along with two Redevelopment Agency strips inside Canal Crossing's block counts (21501-19.01, part of approved Phase 1, and 24301-1.02). Canal Crossing Phase 1 is valued at its known PILOT again; since Dec 15 the Planning Board approval had replaced it with full taxes on 21501-19.01 and -20.01.

**Dec 23, 2026 (county register):** 6102-3 (Grove St) and 6002-6 (Jersey Ave) are treated as NJ Transit rail property in a recorded flood-wall easement (Bk 9876 Pg 265), so they stay out as rail land.

Not settled, still left out: 6001-37 (Hoboken Ave), 7202-3 (622 Marin Blvd) and 26102-5 (Droyers Point). NJDOT owns them, the tax list calls them vacant land, and they are wide enough to build on, but nothing found shows whether they are light rail, highway or spare land.

### Dec 23, 2026: building-changes file and county register

`planning_board/fixes_2026-12-23.py` applies them to `pb_approvals.json` (safe to rerun):

- **54 Jones St** (10704-38.01) had been merged with 25 Cottage St, which is built. It is now its own approval: 190 homes, approved Sep 23, 2025.
- **597 Marin Blvd:** 378 homes (was 344).
- **Added, approved and not started:** 388 7th St (31), 549-551 Pavonia Ave (30), 475 Newark Ave (19), 2624 Kennedy Blvd (6).
- **No decision yet, so valued at the zoning estimate:** 13 Bostwick Ave and 126 Logan Ave.
- **35 Fairview Ave** is on 16703-9 only; the copy on 15701-3 (a gas station) is gone.
- **Now under construction, so out of the gap:** 808 Pavonia Ave, 185 Academy St, 403 Whiton St, 88 Highway 139.
- **Not counted:** the file's undecided applications and agency proposals. They are in the project schedule only.
- **Finished in 2025-26, so out of the gap as well:** the 2025 tax list still showed some as unbuilt, e.g. 70 Mallory Ave (189 homes), 176 West Side Ave (67) and 42-46 Cottage St (45). `projects/under_construction.py` now passes finished projects along too.
- Effect: $408.9M to $409.1M a year.

### Dec 23, 2026, afternoon: two copies of the data compared

`planning_board/fixes_2026-12-23b.py` applies what two other copies had right (`projects/changes/sync_*.csv`):

- **64 cases** that read "heard; outcome not in files" are approved in the city's records.
- **Homes corrected:** 2859-2873 Kennedy Blvd 791 (840 is a later application on hold), 165 Newark Ave 50, 610 Communipaw Ave 8, 285 Forrest St 10, 823 Newark Ave 6, 475 Newark Ave 20, 146 Academy St 14.
- **Lots corrected:** 306 Johnston Ave is 17504-16. 176 West Side Ave is 23802-1.01, so 236 West Side Ave (23801-1) is back in the gap at what its zoning allows.
- **Removed:** 203 Baldwin Ave (approval withdrawn), 274-276 Columbia Ave (expired) and a second copy of 40 Lembeck Ave.
- **38 Cottage St** stays at its approved 648 homes; the 1,033-home plan is pending.
- Effect: $409.1M to $408.5M a year.

### Dec 15, 2026: Planning Board pull

- `planning_board/apply_pull.py` applies that pull to `pb_approvals.json` (run from `buildout/`): it moves each case's last hearing date, sets the hand-checked home-count changes (3000 Kennedy Blvd 1,454; 146 Academy St 13; 212-230 Culver Ave 338 after the Dec 8 amendment; 804-810 West Side Ave 16, from four 4-home applications heard Nov 10 in place of the 32 approved in 2025) and adds the cases that were missing (Holland Gardens at 235 16th St, approved Jul 28, 2026, counted at 561 net new homes; 455 3rd St, 39; 13 Bostwick Ave, 17; 126 Logan Ave, 11; 274-276 Columbia Ave, 8; 179 Liberty Ave, 7; 184 South St, 4). The pull has hearing dates and descriptions but no decisions. The 107 Morgan St amendment (633 to 613 homes) is applied in `projects/schedule.py` and the population lot table, since that building's row comes from the tax list.

### Dec 22, 2026: downtown limit

The downtown demand limit went from 760 to 1,211 homes a year. At 760 the current-zoning gap would have been $375.1M.

## November 2026

- **Neighborhoods:** `hood` now uses the current lot-by-lot names everywhere (`core/out/lot_hood.json`, the names on both maps and in the revaluation model), set in `join.py`. The model's neighborhood tax rates are computed over those areas, so labels, the CSV and the rates agree. Before, the rates used the city's parcel field, with retired names and older boundaries (an unsplit Jackson Hill, Our Lady of Mercy, St. Aedens). The old field is kept as `hood_city_field` in `lots_joined.json`.
- **No density cutoff for approvals (Dec 22, 2026):** approvals above 1,500 homes an acre used to be skipped, on the idea that some of the site's lots were missing. The test threw out real towers and hid bad records, so it's gone. An approval that can't physically fit its matched lots (650 sq ft a home on every floor) is still valued, and is printed as `CHECK LOTS` in `logs_apply_plans.txt`. Fixes made with it (`planning_board/fixes_2026-12-22.py`):
  - Homestead Market, 547-559 Summit Ave: 1,517 homes, moved from block 7905 to 7904. 8-16 Lott St: 1,049 homes, now counted.
  - 80 Journal Square (400): main lot 9403-16.01 added. 76-82 Liberty Ave (53): all four lots. 146 Summit Ave (64): 57 Clifton Pl added.
  - 62-68 Monitor St: the block is 15802, not 18502; the building is already there, so it leaves the gap.
  - 33 Pacific Ave (99 homes, approved Jan 13, 2026): moved from 21508-3 to 21509-3.
  - 42-46 Van Nostrand Ave: a two-lot subdivision that had been read as 515 homes; removed.
  - Not approved, so left at the zoning estimate (`pending` in `pb_approvals.json`): 3000 Kennedy Blvd (1,454, carried to Jan 26, 2027) and 506 Summit Ave (696, carried to Feb 9, 2027).
  - Later Namdar filings are also left out until approved: 34-46 Van Reipen Ave (P2025-0218, 850 homes) and the 1,033-home version of 32-40 Cottage St (P2026-0119; its earlier 648 homes are counted).
- **Approvals already built:** a Planning Board approval now counts as built when the record-by-record home count (`core/out/lot_homes.json`) finds at least 80% of the approved homes on its lots. This catches buildings the tax roll codes only as "COMMON AREA", such as P20-143, The Journal at 2-38 Journal Sq (built 2024–25), which had been valued as an unbuilt approval and classed vacant / parking.
- `pb_approvals.json` marks P20-143 built. The parser that regenerates that file (`planning_board/groups.py`) doesn't apply the home-count check, so `apply_plans.py` does.
- **Jackson Hill** (Nov 1): the rest of the plan gets the normal test; this added 20 lots and $1.0M a year, including 106-108 Monticello Ave.

## October 2026

- **Owner addresses:** Since Oct 29 the address is matched on its standardized form (`core/out/mailing_keys.json`, from `core/mailing.py`): "40 W. 57TH ST.,#23FL.", "40 W 57TH ST FL 23" and "40 WEST 57TH ST" are one key, `40 W 57TH ST|10019`. The old raw-text patterns missed some lots. Added this way: 853 Jersey Ave (Jersey Avenue 18 Land LLC, 322 approved homes) and 100 Town Square Pl to LeFrak; 2-18 Clifton Pl to the 345 Tenth St group; 40 Aetna St to the 551 Fifth Ave group. Effect: the buildout gap falls from $385.7M to $385.3M, together with the home-count fix in `core/parse_modiv.py`.
- **Small lots with the same owner** (Oct 31): Adjacent means sharing an edge, with the same owner name. Each lot is still valued on its own area, and the current-zoning model's assembly test treats them as buildable together. This added about 1,000 small lots and $32M a year, taking the view from $310M on 1,129 sites to $343M on 1,995. About half of the added lots are in R-1 house districts, where one owner holds two or more side-by-side lots.
