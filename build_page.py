"""Assemble the buildout map page (jc-buildout-gap.html) from page_head.html, page_body.html, page_data.json (written
by build_data.py) and page_script.js. Self-contained: open it in any browser."""
import os
H = os.path.dirname(os.path.abspath(__file__))
rd = lambda f: open(os.path.join(H, f)).read()
# Dec 8, 2026: OpenStreetMap street centerlines (core/data/streets), in this page's units: (lon - origin) * 1e5
import json as _json
_o = _json.loads(rd("page_data.json"))["origin"]
_s = _json.load(open(os.path.join(H, "core", "data", "streets", "jc_streets_osm_2026-11-25.json")))
_st = {k: [[round((l[i] - _o[0]) * _o[2]) if i % 2 == 0 else round((l[i] - _o[1]) * _o[2]) for i in range(len(l))] for l in v] for k, v in _s.items()}
html = (rd("page_head.html") + rd("page_body.html") + '<script type="application/json" id="d">' + rd("page_data.json").strip()
        + '</script>\n<script type="application/json" id="st">' + _json.dumps(_st, separators=(",", ":"))
        + '</script>\n<script>\n' + rd("page_script.js") + '</script>\n')
open(os.path.join(H, "jc-buildout-gap.html"), "w").write(html)
print("    jc-buildout-gap.html", f"{len(html) / 1e6:.1f} MB")
