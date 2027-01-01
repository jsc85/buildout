#!/usr/bin/env python3
"""Download Jersey City Zoning Board agenda data from the city's open data portal (data.jerseycitynj.gov).

Run this on your own computer (the portal blocks automated access from where Claude works):

    python3 get_zoning_board.py

It needs only Python 3 (no packages). It makes a folder "zoning_board" next to this script, and for each yearly
agenda dataset saves:
  - <dataset>.csv            every record, as the portal's CSV export
  - <dataset>.json           the same records as JSON (keeps links to attached files)
  - files/<dataset>/...      every attached file (agenda PDFs and similar), if the dataset has attachments
It also searches the portal's catalog for any other dataset with "zoning" in its name and saves the list to
catalog_zoning.csv, so nothing is missed.

Then zip the "zoning_board" folder and upload it to the chat.
"""
import csv, json, os, re, sys, time, urllib.parse, urllib.request

BASE = "https://data.jerseycitynj.gov/api/explore/v2.1"
DATASETS = ["zoning-board-agendas-2021", "zoning-board-agendas-2022", "zoning-board-agenda-2023",
            "zba-agendas-2024", "zb-agendas-2025", "zb-agendas-2026"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zoning_board")
HEAD = {"User-Agent": "Mozilla/5.0 (personal research download)"}


def get(url, binary=False):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEAD), timeout=120) as r:
                data = r.read()
                return data if binary else data.decode("utf-8", "replace")
        except Exception as e:
            print("   retry", attempt + 1, "-", e)
            time.sleep(3)
    return None


def safe(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:150]


def main():
    os.makedirs(OUT, exist_ok=True)
    # 1. anything else on the portal about zoning
    cat = get(BASE + "/catalog/datasets?" + urllib.parse.urlencode({"where": 'search("zoning")', "limit": 100}))
    found = []
    if cat:
        for d in json.loads(cat).get("results", []):
            m = d.get("metas", {}).get("default", {})
            found.append([d.get("dataset_id"), m.get("title"), m.get("records_count"), m.get("modified")])
        with open(os.path.join(OUT, "catalog_zoning.csv"), "w", newline="") as f:
            w = csv.writer(f); w.writerow(["dataset_id", "title", "records", "modified"]); w.writerows(found)
        print("catalog: %d datasets mention zoning" % len(found))
    ids = list(DATASETS) + [x[0] for x in found if x[0] and x[0] not in DATASETS and re.search(r"zb|zoning", x[0])]

    # 2. each dataset: CSV export, JSON export, attachments
    for ds in ids:
        print("==", ds)
        c = get("%s/catalog/datasets/%s/exports/csv?delimiter=%%2C" % (BASE, ds))
        if c is None:
            print("   could not download; skipping"); continue
        open(os.path.join(OUT, ds + ".csv"), "w", encoding="utf-8").write(c)
        j = get("%s/catalog/datasets/%s/exports/json" % (BASE, ds))
        recs = json.loads(j) if j else []
        if j:
            open(os.path.join(OUT, ds + ".json"), "w", encoding="utf-8").write(j)
        print("   %d records" % len(recs))
        # attachments: file fields look like {"url": ..., "filename": ...} or {"id": ..., "filename": ...}
        n = 0
        for rec in recs:
            for v in rec.values():
                for item in (v if isinstance(v, list) else [v]):
                    if not isinstance(item, dict) or not ("url" in item or "id" in item):
                        continue
                    url = item.get("url") or ("%s/catalog/datasets/%s/files/%s" % (BASE, ds, item["id"]))
                    fn = safe(item.get("filename") or os.path.basename(urllib.parse.urlparse(url).path) or "file")
                    d = os.path.join(OUT, "files", ds); os.makedirs(d, exist_ok=True)
                    p = os.path.join(d, fn)
                    if os.path.exists(p):
                        continue
                    b = get(url, binary=True)
                    if b:
                        open(p, "wb").write(b); n += 1
                        time.sleep(0.3)
        # dataset-level attachments (some portals attach the agendas to the dataset itself)
        meta = get("%s/catalog/datasets/%s/attachments" % (BASE, ds))
        if meta:
            try:
                for a in json.loads(meta).get("attachments", []):
                    url = a.get("href") or a.get("url")
                    if not url: continue
                    d = os.path.join(OUT, "files", ds); os.makedirs(d, exist_ok=True)
                    p = os.path.join(d, safe(a.get("title") or a.get("id") or os.path.basename(url)))
                    if not os.path.exists(p):
                        b = get(url, binary=True)
                        if b: open(p, "wb").write(b); n += 1
            except ValueError:
                pass
        print("   %d files downloaded" % n)
    print("\nDone. Zip the folder %s and upload it." % OUT)


if __name__ == "__main__":
    main()
