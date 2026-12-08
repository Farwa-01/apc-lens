# JournalScout: data build (Week 1)

Builds `data/journals.json`: one record per journal, keyed by ISSN, saying whether
it charges an APC. The Chrome extension (Weeks 2–3) will read this file.

## What you need

- Python 3.9 or newer
- A free OpenAlex API key (sign up at openalex.org; the API now needs a key)

## Run it

```bash
pip install -r requirements.txt

# 1. Quick test, DOAJ only (a minute or two)
python build_data.py --skip-openalex

# 2. Full build, DOAJ + OpenAlex (OpenAlex paging can take a while)
python build_data.py --openalex-key YOUR_KEY

# 3. Spot-check journals you know
python lookup.py 1932-6203
python lookup.py "pattern recognition"

# Offline tests (sample data, no internet)
python -m pytest tests/
```

Downloads are saved in `raw/`, so you can rebuild without fetching again:

```bash
python build_data.py --doaj-csv raw/doaj.csv --openalex-json raw/openalex_sources.jsonl
```

## Output

- `data/shards/XX.json`: journals grouped by the first two digits of the ISSN, short
  keys (the map is in `meta.json`). The extension reads these.
- `data/meta.json`: version, build date, licence, credits, key map, shard list.
- `data/journals.json`: everything in one file (kept for now).

## Chrome extension

`python copy_data.py` copies the shards and `meta.json` into `extension/data/`.
See [extension/README.md](extension/README.md) to load it in Chrome.

## Check after the first run

1. **DOAJ columns.** The script prints which DOAJ column it matched to each field.
   DOAJ renames columns now and then; if one shows `None`, adjust `find_column`
   in `load_doaj`.
2. **20 journals you know.** Include your own target journals. Is the APC right?
3. **File size.** The script prints it. If it is above ~15 MB we will shrink it in Week 2.

## Status values

| status | Meaning |
| --- | --- |
| `free` | Fully open access, no APC, no other fees |
| `free_fees` | No APC, but other author fees (submission or page charges) |
| `apc` | Charges an APC (amount shown when known) |
| `subscription` | Not fully open access: a no-APC subscription route usually exists |
| `unknown` | Open access, not in DOAJ, APC unknown |

## Licence

`journals.json` is derived from DOAJ journal metadata, so it is shared under
**CC BY-SA 4.0**, crediting DOAJ (doaj.org) and OpenAlex (openalex.org, CC0).
SCImago does not allow SJR data to be bundled, so the popup only links to each
journal's SCImago page and to Scopus's free Sources search. HJRS data will be added only
if HEC gives permission.
