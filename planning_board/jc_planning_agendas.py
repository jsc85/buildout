#!/usr/bin/env python3
"""
Download Jersey City Planning Board agenda PDFs from data.jerseycitynj.gov
(an Opendatasoft portal) and extract every entry in the "New Business" section.

Usage examples
--------------
  # Find which agenda datasets exist (to get ids for other years)
  python jc_planning_agendas.py --list-datasets

  # Download + extract 2026
  python jc_planning_agendas.py --year 2026

  # Several years at once
  python jc_planning_agendas.py --year 2024 2025 2026

  # Explicit dataset id (if a year's dataset is named differently)
  python jc_planning_agendas.py --dataset planning-board-agendas-2025

  # Re-run extraction only on PDFs already downloaded
  python jc_planning_agendas.py --year 2026 --skip-download

  # Also keep presentations/discussions listed under New Business (default: cases only)
  python jc_planning_agendas.py --year 2026 --skip-download --include-items

  # Only site plan reviews (or several types: --type site-plan subdivision)
  python jc_planning_agendas.py --year 2026 --skip-download --type site-plan

  # Write each New Business section's raw text to disk so you can check the parsing
  python jc_planning_agendas.py --year 2026 --dump-sections

Outputs (in --out, default ./planning_board/):
  pdfs/<dataset>/*.pdf          downloaded agendas (re-runs skip existing files)
  new_business.json             one record per entry, with parsed fields
  new_business.csv              same, flattened, one column per field label
  sections/<dataset>/*.txt      (with --dump-sections) raw section text

Requires: pip install requests pdfplumber
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

import pdfplumber
import requests

BASE = "https://data.jerseycitynj.gov"
API = f"{BASE}/api/explore/v2.1"
UA = {"User-Agent": "jc-planning-agenda-scraper/1.0 (personal research)"}

# Dataset ids that don't follow the planning-board-agendas-<year> pattern.
# Years not listed here fall back to that pattern (works for 2025, 2026).
DATASET_IDS = {
    "2021": "pb-action-agendas-2021",
    "2022": "planning-board-agendas-2022",
    "2023": "pb-agendas-2023",
    "2024": "planning-board-agendas-from-2024",
}


def dataset_for_year(year: str) -> str:
    return DATASET_IDS.get(str(year), f"planning-board-agendas-{year}")

# --------------------------------------------------------------------------
# Section detection patterns. These are the parts most likely to need
# tuning once you see real agendas; use --dump-sections to check them.
# --------------------------------------------------------------------------

# Optional list-numbering prefix: "9.", "9)", "IX.", "A.", "(9)"
NUM = r"(?:\(?(?:\d{1,2}|[IVXLC]{1,6}|[A-Z])[.)]\s*)?"

NEW_BUSINESS_RE = re.compile(rf"^\s*{NUM}new\s+business\b\s*:?", re.I)

# Headings that typically follow New Business. The section ends at the
# first *heading-like* line (short, starts with one of these) after it.
END_HEADINGS = [
    r"old\s+business", r"unfinished\s+business", r"other\s+business",
    r"memoriali[sz]ation", r"resolutions?\s+(?:for|to\s+be)\s+memoriali[sz]ed",
    r"executive\s+session", r"closed\s+session", r"adjourn(?:ment)?",
    r"public\s+(?:comment|portion|session)", r"open\s+to\s+the\s+public",
    r"approval\s+of\s+(?:the\s+)?minutes", r"correspondence",
    r"director'?s\s+report", r"reports?\s+of", r"discussion\s+items?",
]
END_RE = re.compile(rf"^\s*{NUM}(?:{'|'.join(END_HEADINGS)})\b", re.I)
MAX_HEADING_LEN = 80  # a line longer than this is body text, not a heading

# ---- Case numbers ---------------------------------------------------------
# Jersey City planning cases look like P20-139 or P2025-0255. Agendas also
# contain typos: "P21 -045", "P23 – 062", "P2024‐0010" (Unicode hyphen), and
# a missing letter ("22-232", "2023-0067"). Everything is normalised to
# P20-139 / P2025-0255 form.
DASH = r"[-\u2010\u2011\u2012\u2013\u2014]"
_NUM_CORE = rf"(?:\d{{4}}|\d{{2}})\s*{DASH}\s*\d{{2,4}}(?:\.\d+)?"
# Prefix required: used when scanning free text, so that things like
# "Council resolution 23-676" are not mistaken for case numbers
CASE_NO_RE = re.compile(rf"(?<![A-Za-z0-9])[PZ]\s?{_NUM_CORE}(?![\d{DASH}])")
# Prefix optional: only used on a line already known to name the case
CASE_NO_LOOSE = rf"(?<![A-Za-z0-9])(?:[PZ]\s?)?{_NUM_CORE}(?![\d])"


def normalize_case_no(raw: str) -> str:
    s = re.sub(r"\s+", "", re.sub(DASH, "-", raw)).upper()
    return s if s[0] in "PZ" else "P" + s


# ---- Field labels -----------------------------------------------------------
# Labels that appear in the agendas, longest first. Variants on the right
# are merged into the canonical name on the left.
LABELS = {
    "Authorized By City Council": [], "Authorized By": [],
    "Council Resolution": [], "Previous Approvals": [],
    "Project Description": [], "Review Planner": ["Review Planners"],
    "Petitioned By": [], "Petitioner": [],
    "Block/Lot": ["Blocks/Lots", "Block/Lots"],
    "Description": [], "Applicant": ["Applicants"], "Attorney": ["Attorneys"],
    "Address": ["Addresses"], "Variances": ["Variance"],
    "Deviations": ["Deviation"], "Waivers": ["Waiver"],
    "Decision": ["Decisions"], "Property": [], "Zoning": [], "Zone": ["Zones"],
    "Block": ["Blocks", "Block(s)"], "Lot": ["Lots", "Lot(s)"], "Ward": ["Wards"], "Case": [], "For": [],
}
CANONICAL = {v.lower(): k for k, vs in LABELS.items() for v in [k, *vs]}

# A known label followed by a colon somewhere *inside* a line, e.g.
# "Case: P2024-0010 For: Conditional Use Address: 497 Communipaw Avenue"
# or "Street.Variances: Lot coverage". Case-sensitive (Title or UPPER) so
# ordinary prose isn't split.
MIDLINE_LABEL_RE = re.compile(
    r"(?<=[\s.,;)])\s*(?=(?:" + "|".join(
        # first letter must be a capital; the rest may be any case
        re.escape(l[0].upper()) + "(?i:" + re.escape(l[1:]).replace(r"\ ", r"\s+") + ")"
        for l in sorted(CANONICAL, key=len, reverse=True)
    ) + r")\s*:)")

# Unlabelled outcome at the end of a line: "... variance Approved with conditions 5- 0"
MIDLINE_VOTE_RE = re.compile(
    rf"\s+(?=(?:Approved|APPROVED|Denied|DENIED)\b[^:]*?\d+\s*{DASH}\s*\d+\s*\.?\s*$)")

# A line that is an unlabelled status/outcome: "CARRIED TO MAY 18 ...",
# "Approved with conditions 6-0", "Withdrawn"
STATUS_RE = re.compile(
    r"^(?:CARRIED|Carried|APPROVED|Approved|DENIED|Denied|WITHDRAWN|Withdrawn|"
    r"ADJOURNED|Adjourned|TABLED|Tabled|POSTPONED|Postponed|DISMISSED|Dismissed|"
    r"MEMORIALIZED|Memorialized|NO ACTION|No action|REMOVED|Removed)\b")

# "Label: value" at the start of a line (label must be one of LABELS)
FIELD_RE = re.compile(r"^\s*([A-Za-z][A-Za-z/&#'()\- ]{0,40}?)\s*:\s*(.*)$")
URL_RE = re.compile(r"^\s*https?://", re.I)

# ---- Entry starts -----------------------------------------------------------
# "15. Case P20-139", "11. Case: P2024-0010 For: ...", "9. P2024-0018",
# "a. P2025-0182", "Case No. P21-045". The case number must end the line
# (or be followed by a label), so wrapped prose such as
# "Case No. P2025-0101. Lot 117.01 utilizes ..." is not a new entry.
ITEM_NUM = r"(?P<n>\d{1,3}|[a-zA-Z])[.)]"
CASE_KW = r"(?:case|calendar|for(?=\s*:))\s*(?:no\.?|number|#)?\s*:?"
ENTRY_START_RE = re.compile(
    rf"^\s*(?:{ITEM_NUM}\s*)?(?P<kw>{CASE_KW}\s*)?(?P<num>{CASE_NO_LOOSE})"
    r"\s*(?P<rest>.*)$", re.I)
# "Case: <anything>" with a colon is also a reliable start
CASE_COLON_RE = re.compile(rf"^\s*(?:{ITEM_NUM}\s*)?case\s*(?:no\.?|#)?\s*:\s*\S", re.I)
# Top-level numbered agenda item, e.g. "10. Discussion of ..."
NUMBERED_ITEM_RE = re.compile(r"^\s*(\d{1,3})[.)]\s+\S")
NUMBERED_START_RE = re.compile(r"^\s*\(?(?:\d{1,3}|[a-z]|[ivx]{1,4})[.)]\s+\S", re.I)

# ---- Application types ------------------------------------------------------
# Checked in order against the "For:" field (or the item text if there is no
# "For:"); first match wins. So a combined "Minor Subdivision & Preliminary /
# Final Major Site Plan" counts as a site plan. Keys are the --type choices.
APP_TYPES = {
    "site-plan": ("Site plan", r"site\s*plan|\b(?:major|minor)\s+SP\b"),
    "subdivision": ("Subdivision", r"subdivision"),
    "conditional-use": ("Conditional use", r"conditional\s+use"),
    "interim-use": ("Interim use", r"interim\s+use"),
    "section-31": ("Section 31 review", r"section\s+31"),
    "admin-amendment": ("Administrative amendment", r"administrative\s+amendment"),
    "extension": ("Extension", r"extension"),
    "area-in-need": ("Area in need designation",
                     r"need\s+of\s+(?:re)?development|need\s+of\s+rehabilitation|study\s+area"),
    "plan-policy": ("Plan / policy review",
                    r"redevelopment|master\s*plan|ordinance|code|chapter\s+\d|zoning|fees|"
                    r"historic|design\s+standards|review\s+agent"),
    "signage": ("Signage", r"\bsign"),
}


def classify(fields: dict[str, str], text: str) -> str:
    basis = fields.get("For") or fields.get("Item") or text
    for label, pattern in APP_TYPES.values():
        if re.search(pattern, basis, re.I):
            return label
    return "Other"

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], 1)}
DATE_RE = re.compile(
    r"(january|february|march|april|may|june|july|august|september|october|"
    r"november|december)[\s_,.-]+(\d{1,2})(?:st|nd|rd|th)?[\s_,.-]+(\d{4})", re.I)


# --------------------------------------------------------------------------
# Portal API
# --------------------------------------------------------------------------

def get_json(session: requests.Session, url: str, **params):
    r = session.get(url, params=params or None, timeout=60)
    r.raise_for_status()
    return r.json()


def list_datasets(session: requests.Session, query: str = "planning board") -> list[dict]:
    """Search the catalog, e.g. to find agenda datasets for other years."""
    out, offset = [], 0
    while True:
        data = get_json(session, f"{API}/catalog/datasets",
                        where=f'search("{query}")', limit=100, offset=offset)
        rows = data.get("results", [])
        for d in rows:
            meta = d.get("metas", {}).get("default", {})
            out.append({"dataset_id": d.get("dataset_id"), "title": meta.get("title")})
        offset += len(rows)
        if not rows or offset >= data.get("total_count", 0):
            return out


def _attachment_id(a: dict) -> str | None:
    if a.get("id"):
        return a["id"]
    href = a.get("href") or ""
    if "/attachments/" in href:
        return href.rstrip("/").rsplit("/", 1)[-1]
    return None


def list_attachments(session: requests.Session, dataset_id: str) -> list[dict]:
    """Return [{'id', 'title', 'url'}] for every attachment of a dataset.

    Tries the v2.1 attachments endpoint, then the v2.1 and v1 dataset
    metadata (Opendatasoft has exposed attachments in all three shapes).
    """
    raw: list[dict] = []
    try:
        data = get_json(session, f"{API}/catalog/datasets/{dataset_id}/attachments")
        raw = data.get("attachments", [])
    except requests.HTTPError:
        pass
    if not raw:
        try:
            data = get_json(session, f"{API}/catalog/datasets/{dataset_id}")
            raw = data.get("attachments") or data.get("dataset", {}).get("attachments", [])
        except requests.HTTPError:
            pass
    if not raw:
        data = get_json(session, f"{BASE}/api/datasets/1.0/{dataset_id}/")
        raw = data.get("attachments", [])

    found = []
    for a in raw:
        metas = a.get("metas", {})
        att_id = _attachment_id(a) or _attachment_id(metas)
        if not att_id:
            continue
        title = metas.get("title") or a.get("title") or att_id
        found.append({
            "id": att_id,
            "title": title,
            "mimetype": metas.get("mimetype") or a.get("mimetype", ""),
            "url": f"{API}/catalog/datasets/{dataset_id}/attachments/{att_id}",
        })
    return found


def local_name(att: dict) -> str:
    name = att["title"] if att["title"].lower().endswith(".pdf") else att["id"]
    name = re.sub(r"_pdf$", ".pdf", name, flags=re.I)
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    return re.sub(r"[^\w.\-]+", "_", name)


def download_all(session: requests.Session, dataset_id: str, dest: Path,
                 delay: float = 0.5) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    atts = list_attachments(session, dataset_id)
    pdfs = [a for a in atts if "pdf" in (a["mimetype"] + a["id"] + a["title"]).lower()]
    print(f"[{dataset_id}] {len(pdfs)} PDF attachment(s) found")
    paths = []
    for a in pdfs:
        path = dest / local_name(a)
        paths.append(path)
        if path.exists() and path.stat().st_size > 0:
            continue
        r = session.get(a["url"], timeout=120)
        r.raise_for_status()
        if not r.content.startswith(b"%PDF"):
            print(f"  ! {a['id']}: response is not a PDF, skipped", file=sys.stderr)
            paths.pop()
            continue
        path.write_bytes(r.content)
        print(f"  downloaded {path.name} ({len(r.content) // 1024} KB)")
        time.sleep(delay)
    return paths


# --------------------------------------------------------------------------
# PDF text + section parsing
# --------------------------------------------------------------------------

def pdf_lines(path: Path) -> list[str]:
    lines = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=1.5, y_tolerance=3) or ""
            page_lines = []
            for ln in text.splitlines():
                ln = ln.replace("\u00a0", " ").replace("\u2019", "'").strip()
                # drop page furniture like "Page 2 of 5"
                if ln and not re.fullmatch(r"page\s+\d+(\s+of\s+\d+)?", ln, re.I):
                    page_lines.append(ln)
            # a bare number at the bottom of a page is a page number
            if page_lines and re.fullmatch(r"\d{1,3}", page_lines[-1]):
                page_lines.pop()
            lines.extend(page_lines)
    return lines


def is_heading(line: str, pattern: re.Pattern) -> bool:
    # numbered agenda items ("21. Memorialization of ...") can be any length
    numbered = re.match(r"^\s*(?:\d{1,3}|[IVXLC]{1,6})[.)]\s", line)
    return bool(pattern.match(line)) and (numbered or len(line) <= MAX_HEADING_LEN)


def find_new_business(lines: list[str]) -> tuple[list[str], int | None] | None:
    """Lines between the New Business heading and the next section heading,
    plus the heading's item number (e.g. 6 for "6. New Business")."""
    start = next((i for i, ln in enumerate(lines) if is_heading(ln, NEW_BUSINESS_RE)), None)
    if start is None:
        return None
    num = re.match(r"^\s*\(?(\d{1,3})[.)]", lines[start])
    # Text on the heading line itself after "New Business:" belongs to the section
    first = NEW_BUSINESS_RE.sub("", lines[start], count=1).strip()
    body = [first] if first else []
    for ln in lines[start + 1:]:
        if is_heading(ln, END_RE) or is_heading(ln, NEW_BUSINESS_RE):
            break
        body.append(ln)
    return body, int(num.group(1)) if num else None


def split_run_on_lines(section: list[str]) -> list[str]:
    """Break lines that hold several fields, e.g.
    'Case: P2024-0010 For: Conditional Use Address: 497 Communipaw Ave',
    'Block: 15906 Lot: 1', '... variance Approved with conditions 5-0'."""
    out = []
    for ln in section:
        if URL_RE.match(ln):
            out.append(ln)
            continue
        parts = [q for p in MIDLINE_LABEL_RE.split(ln) for q in MIDLINE_VOTE_RE.split(p)]
        parts = [p.strip() for p in parts if p.strip()]
        # keep an item number with what follows it ("11." + "Case: ...")
        merged: list[str] = []
        for p in parts:
            if merged and re.fullmatch(r"\(?\w{1,3}[.)]", merged[-1]):
                merged[-1] += " " + p
            elif (merged and re.match(r"case\b", p, re.I)
                  and re.fullmatch(r"\d{1,3}[.)]\s*\S{0,3}", merged[-1])):
                merged[-1] = merged[-1].split(".")[0].split(")")[0] + ". " + p
            else:
                merged.append(p)
        out.extend(merged)
    return out


def case_start(line: str) -> tuple[str | None, int | None] | None:
    """If the line starts a case entry, return (normalised case number or
    None, item number or None)."""
    m = ENTRY_START_RE.match(line)
    # a number without its P/Z prefix ("22-232") only counts after "Case:",
    # otherwise "34.01 - 50 x 70" (a lot size) would look like case 01-50
    if m and not m.group("kw") and not re.match(r"[PZ]", m.group("num"), re.I):
        m = None
    if m and (m.group("n") or m.group("kw")):
        rest = m.group("rest").strip()
        n = m.group("n")
        kw = m.group("kw") or ""
        if (n and n.isdigit()) or ":" in kw or not rest or rest[0] in "(-\u2013\u2014,|" or FIELD_RE.match(rest):
            return normalize_case_no(m.group("num")), int(n) if n and n.isdigit() else None
    if CASE_COLON_RE.match(line):
        n = re.match(r"^\s*\(?(\d{1,3})[.)]", line)
        return None, int(n.group(1)) if n else None
    return None


def split_entries(section: list[str], heading_num: int | None = None) -> list[list[str]]:
    """Split section lines into entries.

    An entry starts at a case line ("15. Case P20-139", "9. P2024-0018",
    "a. P2025-0182"), or at a numbered agenda item that continues the
    agenda's numbering (so "10. Discussion of ..." after item 9 is its own
    entry, but a "1." inside a description is not). If nothing matches,
    fall back to any numbered/lettered lines, then to one block."""
    starts, last = [], heading_num
    for i, ln in enumerate(section):
        cs = case_start(ln)
        if cs:
            starts.append(i)
            last = cs[1] if cs[1] is not None else last
            continue
        m = NUMBERED_ITEM_RE.match(ln)
        if m and (int(m.group(1)) == (last or 0) + 1 or (last is None and not starts)):
            starts.append(i)
            last = int(m.group(1))
    if not starts:
        starts = [i for i, ln in enumerate(section) if NUMBERED_START_RE.match(ln)]
    if not starts:
        return [section] if any(x.strip() for x in section) else []
    entries = [section[a:b] for a, b in zip(starts, starts[1:] + [len(section)])]
    # anything before the first start (e.g. an intro note) is kept with the
    # first entry rather than silently dropped
    if starts[0] > 0:
        entries[0] = section[:starts[0]] + entries[0]
    return [e for e in entries if any(x.strip() for x in e)]


def _add(fields: dict[str, str], key: str, value: str) -> str:
    base, n = key, 2
    while key in fields:  # repeated labels, e.g. two "For:" lines
        key, n = f"{base} {n}", n + 1
    fields[key] = value.strip()
    return key


def parse_fields(entry: list[str]) -> dict[str, str]:
    """Turn an entry's lines into {label: value}. Wrapped lines are appended
    to the previous field; URLs go to 'Link'; unlabelled outcomes such as
    'CARRIED TO MAY 18 ...' or 'Approved with conditions 5-0' go to 'Status';
    a heading with no label (e.g. '10. Discussion of ...') goes to 'Item'."""
    fields: dict[str, str] = {}
    current = None
    for ln in entry:
        ln = ln.strip()
        if not ln:
            continue
        cs = None if "Case" in fields else case_start(ln)
        if cs:
            if cs[0]:
                fields["Case"] = cs[0]
                rest = ENTRY_START_RE.match(ln).group("rest").strip()
                if rest and not FIELD_RE.match(rest):  # "9. P2024-0154 Review of fees"
                    current = _add(fields, "Status" if STATUS_RE.match(rest) else "Item", rest)
                    continue
            else:  # "Case: <something that isn't a case number>"
                fields["Case"] = re.sub(r"^.*?case\s*(?:no\.?|#)?\s*:\s*", "", ln, flags=re.I)
            current = None  # unlabelled text after the case line goes to "Item"
            continue
        if URL_RE.match(ln):
            current = _add(fields, "Link", ln)
            continue
        if current and current.startswith("Link") and " " not in ln and ":" not in ln:
            fields[current] += ln  # URL wrapped onto the next line
            continue
        m = FIELD_RE.match(re.sub(r"^\(?\d{1,3}[.)]\s*", "", ln))
        if m:
            label = re.sub(r"\s+", " ", m.group(1)).strip()
            canon = CANONICAL.get(label.lower())
            if canon:  # only known labels; "Building B: 14 Units" stays text
                key = canon
                value = m.group(2)
                if key == "Case":
                    num = re.search(CASE_NO_LOOSE, value)
                    value = normalize_case_no(num.group()) if num else value
                current = _add(fields, key, value)
                continue
        if STATUS_RE.match(ln):
            if "Status" in fields:
                fields["Status"] += "; " + ln
            else:
                fields["Status"] = ln
            current = "Status"
        elif current and not current.startswith("Link"):
            fields[current] = (fields[current] + " " + ln).strip()
        elif current and "Item" in fields:  # prose after a link, continuing an item
            fields["Item"] += " " + ln
            current = "Item"
        else:
            current = _add(fields, "Item", re.sub(r"^\(?\w{1,3}[.)]\s*", "", ln))
    return fields


def meeting_date(path: Path, lines: list[str]) -> str | None:
    for text in (path.stem.replace("_", " "), " ".join(lines[:15])):
        m = DATE_RE.search(text)
        if m:
            try:
                return date(int(m.group(3)), MONTHS[m.group(1).lower()],
                            int(m.group(2))).isoformat()
            except ValueError:
                pass
    return None


def extract_pdf(path: Path, dataset_id: str, dump_dir: Path | None,
                include_items: bool = False) -> list[dict]:
    lines = pdf_lines(path)
    if not lines:
        print(f"  ! {path.name}: no text layer (scanned PDF? needs OCR)", file=sys.stderr)
        return []
    found = find_new_business(lines)
    if found is None:
        print(f"  - {path.name}: no 'New Business' heading found")
        return []
    section, heading_num = found
    if dump_dir:
        dump_dir.mkdir(parents=True, exist_ok=True)
        (dump_dir / f"{path.stem}.txt").write_text("\n".join(section), encoding="utf-8")

    mdate = meeting_date(path, lines)
    records = []
    entries = split_entries(split_run_on_lines(section), heading_num)
    parsed = [(e, parse_fields(e)) for e in entries]
    # Keep only cases (entries with a "Case" line); presentations, discussions,
    # artist certifications etc. are dropped unless --include-items is given
    skipped = sum("Case" not in f for _, f in parsed)
    if not include_items:
        parsed = [(e, f) for e, f in parsed if "Case" in f]
    for i, (entry, fields) in enumerate(parsed, 1):
        text = "\n".join(entry).strip()
        case = fields.get("Case", "")
        case = case if re.fullmatch(r"[PZ]\d{2,4}-\d{2,4}(?:\.\d+)?", case) else ""
        mentioned = [normalize_case_no(c) for c in CASE_NO_RE.findall(text)]
        records.append({
            "dataset": dataset_id,
            "source_file": path.name,
            "meeting_date": mdate,
            "entry_no": i,
            "case_number": case,  # this entry's own case
            "case_numbers": "; ".join(dict.fromkeys(([case] if case else []) + mentioned)),
            "application_type": classify(fields, text),
            "fields": fields,
            "text": text,
        })
    note = "" if include_items or not skipped else f" ({skipped} non-case item(s) skipped)"
    print(f"  {path.name}: {len(records)} new-business entr{'y' if len(records) == 1 else 'ies'}{note}")
    return records


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def write_outputs(records: list[dict], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "new_business.json").write_text(json.dumps(records, indent=2), encoding="utf-8")

    # Field labels ordered by how often they occur, so common ones come first
    counts: dict[str, int] = {}
    for r in records:
        for k in r["fields"]:
            counts[k] = counts.get(k, 0) + 1
    field_cols = sorted(counts, key=lambda k: -counts[k])
    base_cols = ["dataset", "meeting_date", "source_file", "entry_no", "application_type",
                 "case_number", "case_numbers"]

    with open(out / "new_business.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(base_cols + field_cols + ["text"])
        for r in records:
            w.writerow([r[c] for c in base_cols]
                       + [r["fields"].get(c, "") for c in field_cols] + [r["text"]])
    print(f"\nWrote {len(records)} entries to {out / 'new_business.csv'} and .json")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", nargs="*", default=[],
                    help="year(s); looked up in DATASET_IDS, else planning-board-agendas-<year>")
    ap.add_argument("--dataset", nargs="*", default=[], help="explicit dataset id(s)")
    ap.add_argument("--out", type=Path, default=Path("planning_board"))
    ap.add_argument("--skip-download", action="store_true",
                    help="only parse PDFs already in the output folder")
    ap.add_argument("--dump-sections", action="store_true",
                    help="save each New Business section's raw text for checking")
    ap.add_argument("--include-items", action="store_true",
                    help="also keep non-case items (presentations, discussions, "
                         "artist certifications) from the New Business section")
    ap.add_argument("--type", nargs="+", choices=[*APP_TYPES, "other"], metavar="TYPE",
                    help="keep only these application types: "
                         + ", ".join([*APP_TYPES, "other"])
                         + " (e.g. --type site-plan)")
    ap.add_argument("--list-datasets", nargs="?", const="planning board", metavar="QUERY",
                    help="search the catalog for dataset ids and exit")
    args = ap.parse_args()

    session = requests.Session()
    session.headers.update(UA)

    if args.list_datasets:
        for d in list_datasets(session, args.list_datasets):
            print(f"{d['dataset_id']:45}  {d['title']}")
        return

    datasets = args.dataset + [dataset_for_year(y) for y in args.year]
    if not datasets:
        ap.error("give --year and/or --dataset (or --list-datasets)")

    records: list[dict] = []
    for ds in datasets:
        pdf_dir = args.out / "pdfs" / ds
        if args.skip_download:
            paths = sorted(pdf_dir.glob("*.pdf"))
        else:
            try:
                paths = download_all(session, ds, pdf_dir)
            except requests.HTTPError as e:
                print(f"[{ds}] could not list/download attachments: {e}", file=sys.stderr)
                continue
        dump = args.out / "sections" / ds if args.dump_sections else None
        for p in sorted(paths):
            try:
                records.extend(extract_pdf(p, ds, dump, args.include_items))
            except Exception as e:  # one bad PDF shouldn't stop the run
                print(f"  ! {p.name}: {e}", file=sys.stderr)

    records.sort(key=lambda r: (r["meeting_date"] or "", r["source_file"], r["entry_no"]))

    counts: dict[str, int] = {}
    for r in records:
        counts[r["application_type"]] = counts.get(r["application_type"], 0) + 1
    print("\nEntries by application type:")
    for t, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {n:5}  {t}")

    if args.type:
        wanted = {APP_TYPES[t][0] if t in APP_TYPES else "Other" for t in args.type}
        records = [r for r in records if r["application_type"] in wanted]
        print(f"Keeping {len(records)} entries of type: {', '.join(sorted(wanted))}")
    write_outputs(records, args.out)


if __name__ == "__main__":
    main()
