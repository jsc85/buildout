"""Standardized owner mailing address of every lot -> core/out/mailing_keys.json.

    {"10001-1": ["325 9TH ST|07302", "325 9TH ST|07302"], ...}   # [building key, full key with suite / unit]

The tax list writes one mailing address many ways ("40 WEST 57TH ST.", "40 W. 57TH STREET", "40 W 57 ST"), so matching
owners by a pattern on the raw text misses some of a landholder's lots. core/address/jc_address.py (from the companion
addresses-and-owners project) reduces each to one key: number as written, USPS street, ZIP (else city and state), and
for the full key the suite. The building key drops the suite: use it for a landholder's head office, the full key to
link unrelated companies sharing an office building. Each lot's address is that of its first tax-list record.
"""
import os, sys, json
C = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(C, "address"))
from jc_address import mailing_keys

if __name__ == "__main__":
    d = json.load(open(os.path.join(C, "out", "jc_modiv.json")))
    out = {}
    for k, r in d.items():
        b, f = mailing_keys(r.get("street") or "", r.get("city") or "", r.get("zip") or "")
        if b: out[k] = [b, f]
    json.dump(out, open(os.path.join(C, "out", "mailing_keys.json"), "w"), separators=(",", ":"))
    print("mailing keys", len(out), "lots;", len({v[0] for v in out.values()}), "building keys")
