"""
Spot-check the shard files in data/shards/.

Usage:
    python lookup.py 1932-6203            # by ISSN (reads one shard)
    python lookup.py "pattern recognition" # by title words (reads every shard)
"""

import json
import sys
from pathlib import Path

from build_data import SHORT_KEYS, norm_issn, shard_key

DATA_DIR = Path("data")
LONG_KEYS = {v: k for k, v in SHORT_KEYS.items()}

LABELS = {
    "free": "No APC, no other fees",
    "free_fees": "No APC, but other author fees",
    "apc": "Charges an APC",
    "subscription": "Not fully open access: free via subscription route",
    "unknown": "Open access, APC unknown",
}


def load_shard(key, data_dir=DATA_DIR):
    path = Path(data_dir) / "shards" / f"{key}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def expand(short):
    """Short-key record -> long-key record."""
    return {LONG_KEYS.get(k, k): v for k, v in short.items()}


def find_issn(issn, data_dir=DATA_DIR):
    shard = load_shard(shard_key(issn), data_dir)
    if not shard or issn not in shard["i"]:
        return None
    return expand(shard["j"][shard["i"][issn]])


def find_title(words, data_dir=DATA_DIR):
    """Every journal whose title contains all the words. A journal can sit in
    more than one shard, so duplicates are dropped by ISSN list."""
    words = [w.lower() for w in words]
    hits, seen = [], set()
    for path in sorted((Path(data_dir) / "shards").glob("*.json")):
        for short in json.loads(path.read_text(encoding="utf-8"))["j"]:
            j = expand(short)
            key = tuple(j["issns"])
            if key in seen or not all(w in j["title"].lower() for w in words):
                continue
            seen.add(key)
            hits.append(j)
    return hits


def show(j):
    print(f"\n{j['title']}  ({', '.join(j['issns'])})")
    if j.get("publisher"):
        print(f"  Publisher : {j['publisher']}")
    print(f"  Status    : {LABELS.get(j['status'], j['status'])}")
    if j.get("apc_amount"):
        print(f"  APC       : {j['apc_amount']} {j.get('apc_currency', '')}")
    if j.get("apc_usd"):
        print(f"  APC (USD) : {j['apc_usd']}")
    print(f"  In DOAJ   : {'yes' if j.get('doaj') else 'no'}")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    # Windows consoles default to cp1252, which crashes on Urdu/Arabic/etc. titles.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    query = " ".join(sys.argv[1:])
    issn = norm_issn(query)
    if issn:
        j = find_issn(issn)
        if j is None:
            print(f"No journal with ISSN {issn}")
        else:
            show(j)
        return
    hits = find_title(query.split())
    for j in hits[:10]:
        show(j)
    print(f"\n{len(hits)} match(es)" + (", showing 10" if len(hits) > 10 else ""))


if __name__ == "__main__":
    main()
