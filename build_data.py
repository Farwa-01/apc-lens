"""
JournalScout - data build (v1)

Downloads open journal data from DOAJ and OpenAlex, merges it on ISSN,
and writes data/journals.json for the Chrome extension.

Usage:
    python build_data.py --openalex-key YOUR_KEY          # full build
    python build_data.py --doaj-csv my.csv --openalex-json my.jsonl   # use local files
    python build_data.py --skip-openalex                  # DOAJ only (quick test)

Licences:
    DOAJ journal metadata: CC BY-SA 4.0  -> journals.json must also be CC BY-SA 4.0
    OpenAlex: CC0
"""

import argparse
import csv
import io
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

DOAJ_CSV_URL = "https://doaj.org/csv"
OPENALEX_SOURCES_URL = "https://api.openalex.org/sources"
OPENALEX_FIELDS = (
    "id,issn_l,issn,display_name,host_organization_name,"
    "is_oa,is_in_doaj,apc_usd,apc_prices,type,"
    "works_count,last_publication_year,homepage_url"
)

# IEEE Xplore journal pages show no ISSN, only IEEE's journal number, e.g.
# RecentIssue.jsp?punumber=6287639. OpenAlex's homepage_url holds that number for
# many IEEE journals: http://ieeexplore.ieee.org/servlet/opac?punumber=6287639
IEEE_PUNUMBER_RE = re.compile(r"ieeexplore\.ieee\.org/.*[?&]punumber=(\d+)", re.I)

# Short keys used in the shard files (the extension reads these).
# Fields not listed here (openalex_id, sources) stay in journals.json only.
SHORT_KEYS = {
    "title": "t",
    "publisher": "p",
    "status": "s",
    "apc_amount": "a",
    "apc_currency": "c",
    "apc_usd": "u",
    "other_fees": "f",
    "doaj": "d",
    "oa": "o",
    "url": "w",
    "issns": "i",
}

ISSN_RE = re.compile(r"\b(\d{4})-?(\d{3}[\dXx])\b")


# ---------------------------------------------------------------- helpers

def norm_issn(value):
    """Return ISSN as '1234-567X', or None."""
    if not value:
        return None
    m = ISSN_RE.search(str(value))
    if not m:
        return None
    return f"{m.group(1)}-{m.group(2).upper()}"


def yes(value):
    return str(value or "").strip().lower() in {"yes", "y", "true", "1"}


def find_column(headers, *must_contain, exclude=()):
    """Find a CSV header containing all given words (case-insensitive).
    DOAJ renames columns now and then, so we match loosely."""
    for h in headers:
        low = h.lower()
        if all(w in low for w in must_contain) and not any(x in low for x in exclude):
            return h
    return None


def parse_amount(text):
    """'1200 EUR; 1500 USD' -> (1500, 'USD').
    DOAJ may list several prices separated by ';'. The USD price wins if
    there is one, otherwise the first price that parses."""
    if not text:
        return None, None
    prices = [p for p in (_parse_one_amount(part) for part in str(text).split(";"))
              if p[0] is not None]
    if not prices:
        return None, None
    return next((p for p in prices if p[1] == "USD"), prices[0])


def _parse_one_amount(text):
    """'1500 USD' or 'USD 1,500' -> (1500, 'USD'), else (None, None)."""
    m = re.search(r"(\d[\d,\.]*)\s*([A-Za-z]{3})", str(text))
    if not m:
        m2 = re.search(r"([A-Za-z]{3})\s*(\d[\d,\.]*)", str(text))
        if not m2:
            return None, None
        cur, num = m2.group(1), m2.group(2)
    else:
        num, cur = m.group(1), m.group(2)
    try:
        amount = float(num.replace(",", ""))
    except ValueError:
        return None, None
    return (int(amount) if amount.is_integer() else amount), cur.upper()


# ---------------------------------------------------------------- DOAJ

def load_doaj(csv_text):
    reader = csv.DictReader(io.StringIO(csv_text))
    headers = reader.fieldnames or []

    cols = {
        "title": find_column(headers, "journal title", exclude=("alternative",)),
        "issn_print": find_column(headers, "issn", "print"),
        "issn_online": find_column(headers, "eissn") or find_column(headers, "issn", "online"),
        "publisher": find_column(headers, "publisher", exclude=("country",)),
        "apc": find_column(headers, "apc", exclude=("amount", "url", "information")),
        "apc_amount": find_column(headers, "apc", "amount"),
        "other_fees": find_column(headers, "other fees", exclude=("url", "information")),
        "url": find_column(headers, "journal url"),
    }
    print("DOAJ columns detected:")
    for k, v in cols.items():
        print(f"  {k:12} -> {v!r}")
    missing = [k for k in ("title", "apc") if not cols[k]]
    if missing:
        sys.exit(f"ERROR: could not find DOAJ columns {missing}. "
                 f"Headers were: {headers[:40]}")

    journals = []
    for row in reader:
        issns = {norm_issn(row.get(cols["issn_print"] or "")),
                 norm_issn(row.get(cols["issn_online"] or ""))} - {None}
        if not issns:
            continue
        amount, currency = parse_amount(row.get(cols["apc_amount"] or ""))
        journals.append({
            "title": (row.get(cols["title"]) or "").strip(),
            "publisher": (row.get(cols["publisher"] or "") or "").strip(),
            "issns": sorted(issns),
            "doaj": True,
            "oa": True,
            "apc": yes(row.get(cols["apc"])),
            "apc_amount": amount,
            "apc_currency": currency,
            "other_fees": yes(row.get(cols["other_fees"] or "")) if cols["other_fees"] else None,
            "url": (row.get(cols["url"] or "") or "").strip() or None,
        })
    print(f"DOAJ: {len(journals):,} journals with an ISSN")
    return journals


# ---------------------------------------------------------------- OpenAlex

def fetch_openalex(api_key, out_path, per_page=200, pause=0.15):
    """Page through all OpenAlex journal sources with cursor paging and
    save one JSON object per line (so a crash can be inspected)."""
    import requests

    cursor = "*"
    n = 0
    with open(out_path, "w", encoding="utf-8") as f:
        while cursor:
            params = {
                "filter": "type:journal",
                "per-page": per_page,
                "cursor": cursor,
                "select": OPENALEX_FIELDS,
                "api_key": api_key,
            }
            for attempt in range(5):
                r = requests.get(OPENALEX_SOURCES_URL, params=params, timeout=60)
                if r.status_code == 200:
                    break
                print(f"  OpenAlex HTTP {r.status_code}, retrying...")
                time.sleep(2 ** attempt)
            else:
                sys.exit(f"ERROR: OpenAlex kept failing: {r.status_code} {r.text[:200]}")
            data = r.json()
            for src in data.get("results", []):
                f.write(json.dumps(src) + "\n")
                n += 1
            cursor = data.get("meta", {}).get("next_cursor")
            if n and n % 10000 < per_page:
                print(f"  OpenAlex: {n:,} sources so far")
            time.sleep(pause)
    print(f"OpenAlex: saved {n:,} sources to {out_path}")


def load_openalex(jsonl_path):
    journals = []
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            s = json.loads(line)
            issns = {norm_issn(x) for x in (s.get("issn") or [])}
            issns.add(norm_issn(s.get("issn_l")))
            issns.discard(None)
            if not issns:
                continue
            amount = currency = None
            prices = s.get("apc_prices") or []
            if prices:
                amount, currency = prices[0].get("price"), prices[0].get("currency")
            journals.append({
                "title": s.get("display_name") or "",
                "publisher": s.get("host_organization_name") or "",
                "issns": sorted(issns),
                "doaj": bool(s.get("is_in_doaj")),
                "oa": bool(s.get("is_oa")),
                "apc_amount": amount,
                "apc_currency": currency,
                "apc_usd": s.get("apc_usd"),
                "openalex_id": (s.get("id") or "").rsplit("/", 1)[-1] or None,
                "homepage_url": s.get("homepage_url"),
            })
    print(f"OpenAlex: {len(journals):,} journals with an ISSN")
    return journals


# ---------------------------------------------------------------- merge

def status_for(j):
    """One word the badge can show.
    free        - fully open access, no APC, no other fees
    free_fees   - no APC, but other author fees (submission/page charges)
    apc         - charges an APC
    subscription- not fully OA: a no-APC (subscription) route usually exists
    unknown     - OA journal not in DOAJ, APC unknown
    """
    if j.get("doaj"):
        if j.get("apc"):
            return "apc"
        return "free_fees" if j.get("other_fees") else "free"
    if not j.get("oa"):
        return "subscription"
    if j.get("apc_usd") == 0:
        return "free"
    if j.get("apc_usd"):
        return "apc"
    return "unknown"


def merge(doaj, openalex):
    """DOAJ wins on fees (it is the primary source); OpenAlex adds
    the journals DOAJ does not cover and fills gaps."""
    records = []
    by_issn = {}

    def add(rec):
        records.append(rec)
        for i in rec["issns"]:
            by_issn.setdefault(i, rec)

    for d in doaj:
        add(dict(d, sources=["doaj"]))

    for o in openalex:
        hit = next((by_issn[i] for i in o["issns"] if i in by_issn), None)
        if hit:
            hit["sources"] = sorted(set(hit["sources"]) | {"openalex"})
            hit["openalex_id"] = o.get("openalex_id")
            if hit.get("apc_usd") is None:
                hit["apc_usd"] = o.get("apc_usd")
            new = set(o["issns"]) - set(hit["issns"])
            if new:
                hit["issns"] = sorted(set(hit["issns"]) | new)
                for i in new:
                    by_issn.setdefault(i, hit)
        else:
            add(dict(o, sources=["openalex"]))

    for r in records:
        r["status"] = status_for(r)
    return records, by_issn


def shard_key(issn):
    """'1932-6203' -> '19'."""
    return issn[:2]


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def ieee_journals(openalex):
    """IEEE journal number -> ISSN, from OpenAlex homepage URLs.
    Empty until the OpenAlex download includes homepage_url."""
    out = {}
    for o in openalex:
        m = IEEE_PUNUMBER_RE.search(o.get("homepage_url") or "")
        if m and o["issns"]:
            out.setdefault(m.group(1), o["issns"][0])
    return out


def write_output(records, out_path, ieee=None):
    """Writes, next to out_path:
      journals.json   - everything in one file, long keys (kept for now)
      meta.json       - version, date, licence, credits, key map, shard list
      shards/XX.json  - {"j": [journals, short keys], "i": {issn: index in j}}
                        XX = first two digits of the ISSN. A journal whose
                        ISSNs start differently appears in each of their shards.
      ieee.json       - {IEEE journal number: ISSN}, see ieee_journals()
    """
    ieee = ieee or {}
    keep = ("title", "publisher", "status", "apc_amount", "apc_currency",
            "apc_usd", "other_fees", "doaj", "oa", "url", "openalex_id", "sources")
    journals, index = [], {}
    for i, r in enumerate(records):
        journals.append({k: r[k] for k in keep if r.get(k) not in (None, "", [])}
                        | {"issns": r["issns"]})
        for issn in r["issns"]:
            index.setdefault(issn, i)

    meta = {
        "version": 2,
        "built": date.today().isoformat(),
        "license": "CC BY-SA 4.0",
        "credits": [
            "DOAJ journal metadata (CC BY-SA 4.0) - https://doaj.org",
            "OpenAlex (CC0) - https://openalex.org",
        ],
    }
    out_dir = out_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    # journals.json (single file, long keys)
    out_path.write_text(_dump(meta | {"journals": journals, "issn_index": index}),
                        encoding="utf-8")

    # shards
    shards = {}
    for i, j in enumerate(journals):
        short = {SHORT_KEYS[k]: v for k, v in j.items() if k in SHORT_KEYS}
        for issn in j["issns"]:
            if index.get(issn) != i:   # ISSN already claimed by an earlier journal
                continue
            shard = shards.setdefault(shard_key(issn), {"j": [], "i": {}, "_pos": {}})
            if i not in shard["_pos"]:
                shard["_pos"][i] = len(shard["j"])
                shard["j"].append(short)
            shard["i"][issn] = shard["_pos"][i]

    shard_dir = out_dir / "shards"
    shard_dir.mkdir(exist_ok=True)
    for old in shard_dir.glob("*.json"):   # drop shards from an earlier build
        old.unlink()
    sizes = {}
    for key, shard in sorted(shards.items()):
        p = shard_dir / f"{key}.json"
        p.write_text(_dump({"j": shard["j"], "i": shard["i"]}), encoding="utf-8")
        sizes[key] = p.stat().st_size

    (out_dir / "ieee.json").write_text(_dump(dict(sorted(ieee.items()))), encoding="utf-8")

    meta_path = out_dir / "meta.json"
    meta_path.write_text(_dump(meta | {"keys": SHORT_KEYS, "shards": sorted(shards),
                                       "ieee_journals": len(ieee)}),
                         encoding="utf-8")

    counts = {}
    for j in journals:
        counts[j["status"]] = counts.get(j["status"], 0) + 1
    print(f"\nWrote {out_path} ({out_path.stat().st_size / 1e6:.1f} MB), "
          f"{len(journals):,} journals")
    for k in sorted(counts, key=counts.get, reverse=True):
        print(f"  {k:13} {counts[k]:,}")
    if sizes:
        big = max(sizes, key=sizes.get)
        print(f"Wrote {len(sizes)} shards to {shard_dir} "
              f"({sum(sizes.values()) / 1e6:.1f} MB total, "
              f"largest {big}.json {sizes[big] / 1e6:.2f} MB)")
    print(f"Wrote {meta_path}")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Build data/journals.json for JournalScout")
    ap.add_argument("--doaj-csv", help="use a local DOAJ CSV instead of downloading")
    ap.add_argument("--openalex-json", help="use a local OpenAlex .jsonl instead of fetching")
    ap.add_argument("--openalex-key", help="free OpenAlex API key (needed to fetch)")
    ap.add_argument("--skip-openalex", action="store_true", help="DOAJ only")
    ap.add_argument("--out", default="data/journals.json")
    args = ap.parse_args()

    raw = Path("raw")
    raw.mkdir(exist_ok=True)

    # DOAJ
    if args.doaj_csv:
        csv_text = Path(args.doaj_csv).read_text(encoding="utf-8-sig")
    else:
        import requests
        print("Downloading DOAJ journal CSV...")
        r = requests.get(DOAJ_CSV_URL, timeout=300)
        r.raise_for_status()
        csv_text = r.content.decode("utf-8-sig")
        (raw / "doaj.csv").write_text(csv_text, encoding="utf-8")
    doaj = load_doaj(csv_text)

    # OpenAlex
    openalex = []
    if not args.skip_openalex:
        path = Path(args.openalex_json) if args.openalex_json else raw / "openalex_sources.jsonl"
        if not args.openalex_json:
            if not args.openalex_key:
                sys.exit("ERROR: pass --openalex-key (free from openalex.org), "
                         "or --skip-openalex for a DOAJ-only build.")
            print("Fetching OpenAlex journal sources (takes a while)...")
            fetch_openalex(args.openalex_key, path)
        openalex = load_openalex(path)

    records, _ = merge(doaj, openalex)
    ieee = ieee_journals(openalex)
    print(f"IEEE journal numbers mapped to ISSNs: {len(ieee):,}"
          + ("" if ieee else " (the OpenAlex download has no homepage_url yet)"))
    write_output(records, Path(args.out), ieee)


if __name__ == "__main__":
    main()
