# Address tools (shared)

Copied unchanged from the companion addresses-and-owners project (Oct 2026), which works on the same 2026 MOD IV list and tax-map lots with MAYNARD's `block-lot` keys.

| File | Use in MAYNARD |
|---|---|
| `jc_address.py` | `mailing_keys(street, city, zip)` standardizes an owner's mailing address to one key. `core/mailing.py` uses it to write `core/out/mailing_keys.json`, and the buildout model matches landholders on it (`buildout/land_bank.json`, `mail_keys`). |
| `match_address.py`, `jc_address_lookup.csv`, `jc_street_names.csv` | `Matcher(...).match("70 Columbus")` turns a typed Jersey City address into a lot (exact, near or fuzzy, with a confidence). The PILOT-list matching (`buildout/pilot/flag.py`, third pass) uses it for list entries named by an address. |
| `build_address_lookup.py` | Rebuilds `jc_address_lookup.csv` from the tax list and `lots.geojson`. |

Known limits, found in our use:
- A street name used once in the tax list is merged into the common one. As a result, "33 PARK AVE" (a PILOT-list name) matches 33 Park St, an unrelated house. `flag.py` therefore requires the suffix as written to agree.
- "NY AVE" isn't expanded to New York Ave.
