"""Offline test with made-up sample data. Run: python -m pytest tests/"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build_data import (OPENALEX_FIELDS, ieee_journals, load_doaj,  # noqa: E402
                        load_openalex, merge, norm_issn, parse_amount)

DOAJ_SAMPLE = """Journal title,Journal URL,Alternative title,Journal ISSN (print version),Journal EISSN (online version),Publisher,Country of publisher,APC,APC information URL,APC amount,Has other fees,Other fees information URL
Free Diamond Journal,https://diamond.example,,1111-1111,2222-222X,Uni Press,Pakistan,No,,,No,
Pay Journal,https://pay.example,,,3333-3333,Big OA,Switzerland,Yes,https://pay.example/apc,2600 CHF; 2800 USD,No,
Fee Journal,https://fee.example,,4444-4444,,Society,Brazil,No,,,Yes,https://fee.example/fees
No ISSN Journal,https://none.example,,,,X,Y,No,,,No,
"""

OPENALEX_SAMPLE = [
    # same journal as Pay Journal, adds an extra ISSN
    {"id": "https://openalex.org/S1", "issn_l": "3333-3333", "issn": ["3333-3333", "5555-5555"],
     "display_name": "Pay Journal", "host_organization_name": "Big OA",
     "is_oa": True, "is_in_doaj": True, "apc_usd": 2800,
     "apc_prices": [{"price": 2600, "currency": "CHF"}]},
    # subscription / hybrid journal
    {"id": "https://openalex.org/S2", "issn_l": "6666-6666", "issn": ["6666-6666"],
     "display_name": "Hybrid Journal", "host_organization_name": "IEEE",
     "is_oa": False, "is_in_doaj": False, "apc_usd": None, "apc_prices": None,
     "homepage_url": "http://ieeexplore.ieee.org/servlet/opac?punumber=1234"},
    # OA, not in DOAJ, APC unknown
    {"id": "https://openalex.org/S3", "issn_l": "7777-7777", "issn": ["7777-7777"],
     "display_name": "Mystery OA", "host_organization_name": "Unknown",
     "is_oa": True, "is_in_doaj": False, "apc_usd": None, "apc_prices": []},
    # no ISSN -> dropped
    {"id": "https://openalex.org/S4", "issn_l": None, "issn": None,
     "display_name": "No ISSN", "is_oa": True},
]


def test_helpers():
    assert norm_issn("2222222x") == "2222-222X"
    assert norm_issn("ISSN: 1932-6203") == "1932-6203"
    assert norm_issn("") is None
    assert parse_amount("2600 CHF; 2800 USD") == (2800, "USD")
    assert parse_amount("1000 PKR; 10 USD") == (10, "USD")
    assert parse_amount("1700 CHF; 1710 EUR") == (1700, "CHF")  # no USD: first wins
    assert parse_amount("USD 1,500") == (1500, "USD")
    assert parse_amount("") == (None, None)


def build(tmp_path):
    jl = tmp_path / "oa.jsonl"
    jl.write_text("\n".join(json.dumps(x) for x in OPENALEX_SAMPLE))
    records, by_issn = merge(load_doaj(DOAJ_SAMPLE), load_openalex(jl))
    return records, by_issn


def test_merge_statuses(tmp_path):
    records, by_issn = build(tmp_path)
    assert len(records) == 5  # 3 DOAJ + Hybrid + Mystery
    assert by_issn["2222-222X"]["status"] == "free"
    assert by_issn["3333-3333"]["status"] == "apc"
    assert by_issn["3333-3333"]["apc_amount"] == 2800
    assert by_issn["3333-3333"]["apc_currency"] == "USD"
    assert by_issn["5555-5555"] is by_issn["3333-3333"]   # extra ISSN joined
    assert by_issn["3333-3333"]["sources"] == ["doaj", "openalex"]
    assert by_issn["4444-4444"]["status"] == "free_fees"
    assert by_issn["6666-6666"]["status"] == "subscription"
    assert by_issn["7777-7777"]["status"] == "unknown"


def test_openalex_fields():
    fields = OPENALEX_FIELDS.split(",")
    assert "works_count" in fields and "last_publication_year" in fields
    assert "homepage_url" in fields


def test_ieee_journals(tmp_path):
    jl = tmp_path / "oa.jsonl"
    jl.write_text("\n".join(json.dumps(x) for x in OPENALEX_SAMPLE))
    assert ieee_journals(load_openalex(jl)) == {"1234": "6666-6666"}
    # other homepages, or IEEE pages without a journal number, are ignored
    assert ieee_journals([{"issns": ["1111-1111"], "homepage_url": "https://www.computer.org/tpami"},
                          {"issns": ["2222-222X"], "homepage_url": "https://ieeexplore.ieee.org/"},
                          {"issns": ["3333-3333"], "homepage_url": None}]) == {}


def run_build(tmp_path):
    csv_path = tmp_path / "doaj.csv"
    csv_path.write_text(DOAJ_SAMPLE)
    jl = tmp_path / "oa.jsonl"
    jl.write_text("\n".join(json.dumps(x) for x in OPENALEX_SAMPLE))
    out = tmp_path / "data" / "journals.json"
    subprocess.run([sys.executable, str(ROOT / "build_data.py"),
                    "--doaj-csv", str(csv_path), "--openalex-json", str(jl),
                    "--out", str(out)], check=True, cwd=tmp_path)
    return out.parent


def test_end_to_end(tmp_path):
    data_dir = run_build(tmp_path)
    data = json.loads((data_dir / "journals.json").read_text(encoding="utf-8"))
    assert data["license"] == "CC BY-SA 4.0"
    j = data["journals"][data["issn_index"]["5555-5555"]]
    assert j["title"] == "Pay Journal" and j["status"] == "apc"


def test_meta_and_shards(tmp_path):
    data_dir = run_build(tmp_path)
    meta = json.loads((data_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["license"] == "CC BY-SA 4.0"
    assert meta["ieee_journals"] == 1
    assert json.loads((data_dir / "ieee.json").read_text(encoding="utf-8")) == {"1234": "6666-6666"}
    assert len(meta["credits"]) == 2 and meta["built"]
    assert "journals" not in meta                      # meta stays small
    # one shard per first-two-digits of every ISSN in the sample
    expected = {"11", "22", "33", "44", "55", "66", "77"}
    assert set(meta["shards"]) == expected
    assert {p.stem for p in (data_dir / "shards").glob("*.json")} == expected

    s33 = json.loads((data_dir / "shards" / "33.json").read_text(encoding="utf-8"))
    rec = s33["j"][s33["i"]["3333-3333"]]
    assert rec["t"] == "Pay Journal" and rec["s"] == "apc"
    assert rec["a"] == 2800 and rec["c"] == "USD" and rec["u"] == 2800
    assert rec["i"] == ["3333-3333", "5555-5555"]
    assert "title" not in rec                           # short keys only
    assert "x" not in rec and "r" not in rec            # openalex_id, sources dropped
    assert "openalex_id" not in rec and "sources" not in rec

    # the shared journal sits in both its shards; 11 and 22 hold the same journal
    s55 = json.loads((data_dir / "shards" / "55.json").read_text(encoding="utf-8"))
    assert s55["j"][s55["i"]["5555-5555"]] == rec
    s11 = json.loads((data_dir / "shards" / "11.json").read_text(encoding="utf-8"))
    assert list(s11["i"]) == ["1111-1111"] and len(s11["j"]) == 1


def test_stale_shards_removed(tmp_path):
    stale = tmp_path / "data" / "shards" / "99.json"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}")
    run_build(tmp_path)
    assert not stale.exists()


def test_copy_data(tmp_path):
    from copy_data import copy_data
    data_dir = run_build(tmp_path)
    dst = tmp_path / "extension" / "data"
    (dst / "shards").mkdir(parents=True)
    (dst / "shards" / "99.json").write_text("{}")             # stale, must go
    assert copy_data(data_dir, dst) == 7
    assert (dst / "ieee.json").read_text(encoding="utf-8") == \
        (data_dir / "ieee.json").read_text(encoding="utf-8")
    assert (dst / "meta.json").read_text(encoding="utf-8") == \
        (data_dir / "meta.json").read_text(encoding="utf-8")
    assert {p.stem for p in (dst / "shards").glob("*.json")} == \
        {p.stem for p in (data_dir / "shards").glob("*.json")}


def test_lookup_reads_shards(tmp_path):
    import lookup
    data_dir = run_build(tmp_path)
    j = lookup.find_issn("5555-5555", data_dir)
    assert j["title"] == "Pay Journal" and j["apc_currency"] == "USD"
    assert lookup.find_issn("2222-222X", data_dir)["status"] == "free"
    assert lookup.find_issn("9999-9999", data_dir) is None   # no such shard
    assert lookup.find_issn("1111-1112", data_dir) is None   # shard, no ISSN
    hits = lookup.find_title(["pay"], data_dir)
    assert [h["title"] for h in hits] == ["Pay Journal"]     # not listed twice
