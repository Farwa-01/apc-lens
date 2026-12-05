# APC Lens: Chrome extension (v1)

Shows on the toolbar whether the journal on the current page charges an APC.

| Badge | Meaning |
| --- | --- |
| green **FREE** | No APC, no other fees |
| amber **FEE** | No APC, but other author fees (submission or page charges) |
| amber **$** | Charges an APC |
| blue **SUB** | Not fully open access: free via the subscription route |
| grey **?** | Open access with no fee listed, or ISSN not in the data |
| no badge | No ISSN found on the page |

Click the icon for the journal name, publisher, ISSN and status, or to look up any ISSN.

## Load it in Chrome

1. Build the data and copy it in (from the project folder):
   ```bash
   python build_data.py --doaj-csv raw/doaj.csv --openalex-json raw/openalex_sources.jsonl
   python copy_data.py
   ```
   This puts `meta.json` and `shards/` into `extension/data/`. Without them every
   journal shows as not found.
2. Open `chrome://extensions`.
3. Turn on **Developer mode** (top right).
4. Click **Load unpacked** and choose the `extension` folder.
5. Pin APC Lens from the puzzle-piece menu so the badge is visible.
6. Open a journal page, e.g. https://journals.plos.org/plosone/ (badge **$**).

After rebuilding the data or changing the code, run `python copy_data.py` again
and click the reload icon on the APC Lens card in `chrome://extensions`. Tabs that
were already open need a reload too.

## How it works

- `content.js` (with `lib.js`) runs on every http/https page. It reads the ISSNs from
  the `citation_issn`, `prism.issn`, `prism.eIssn` and `dc.identifier` meta tags. If
  there are none, it looks for "ISSN 1234-5678" in the visible text. ISSNs with a wrong
  check digit are ignored. On single-page sites it checks again when the URL changes.
- `background.js` (service worker) loads `data/shards/XX.json` for the first two
  digits of the ISSN, keeps loaded shards in memory, and sets the badge for that tab.
- `popup.html` / `popup.js` show the result for the current tab and the ISSN search.
- `lib.js` holds the shared logic (ISSN checks, badge colours, status wording).

## Permissions

- **storage**: remembers each tab's result while the browser is open
  (`chrome.storage.session`; cleared when Chrome closes).
- The content script runs on all http/https pages, so Chrome warns that the
  extension can "read and change your data on all websites". It only reads meta tags
  and page text, sends nothing off your computer, and makes no network requests: all
  data is bundled.

## Data and licence

Journal data from DOAJ (CC BY-SA 4.0) and OpenAlex (CC0). `data/` is therefore shared
under CC BY-SA 4.0.
