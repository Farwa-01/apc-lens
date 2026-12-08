# JournalScout: Chrome extension (v1)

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
Each journal also gets links to its SCImago page and to Scopus's free Sources search,
plus a **Copy ISSN** button for pasting into the Scopus search
(links only: no SJR or Scopus data is stored or shown).

## Where it works

- **Automatically** (badge appears on its own) on: sciencedirect.com, link.springer.com,
  nature.com, ieeexplore.ieee.org, mdpi.com, onlinelibrary.wiley.com, tandfonline.com,
  frontiersin.org, journals.plos.org, sagepub.com and doaj.org.
- **On any other page when you click the icon**: for example OJS journals, which run on
  thousands of university domains (`…/index.php/journal/…`). The popup reads that one
  page, then shows the result and sets the badge.
- The ISSN search in the popup works on every page.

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
5. Pin JournalScout from the puzzle-piece menu so the badge is visible.
6. Open a journal page, e.g. https://journals.plos.org/plosone/ (badge **$**).

After rebuilding the data or changing the code, run `python copy_data.py` again
and click the reload icon on the JournalScout card in `chrome://extensions`. Tabs that
were already open need a reload too.

## How it works

- `content.js` (with `lib.js`) runs on the journal sites above, or is injected by the
  popup on other pages. It reads the ISSNs from, in order, the first that has any:
  1. the `citation_issn`, `prism.issn`, `prism.eIssn` and `dc.identifier` meta tags;
  2. schema.org structured data (`<script type="application/ld+json">` with `issn`),
     e.g. Springer journal pages;
  3. IEEE Xplore's page data (`xplGlobal.document.metadata`), on article pages;
  4. "ISSN 1234-5678" in the visible text, also when the label and number are in
     separate elements (Springer's and IEEE's "Electronic ISSN" lists).

  ISSNs with a wrong check digit are ignored. If nothing is found at first, it watches
  the page for 5 seconds and reads it again as content appears (IEEE builds its pages
  after loading). On single-page sites it checks again when the URL changes, and it
  clears the badge when you leave the page.
- IEEE Xplore journal pages (`RecentIssue.jsp?punumber=…`) show no ISSN at all. The
  extension looks up IEEE's journal number in `data/ieee.json`, built from OpenAlex
  homepage links. That covers IEEE Access and other journals whose OpenAlex homepage is
  an IEEE Xplore link; the map is filled by a full build (`--openalex-key`).
- `background.js` (service worker) loads `data/shards/XX.json` for the first two
  digits of the ISSN, keeps loaded shards in memory, and sets the badge for that tab.
- `popup.html` / `popup.js` show the result for the current tab (reading the page
  first if needed) and the ISSN search.
- `lib.js` holds the shared logic (ISSN checks, badge colours, status wording).

## Permissions

- **Journal sites** (the list above): Chrome warns that the extension can "read and
  change your data" on those sites. That is the content script.
- **activeTab** and **scripting**: let the popup read the current page when you click
  the icon, and only then. No install warning.
- **storage**: remembers each tab's result while the browser is open
  (`chrome.storage.session`; cleared when Chrome closes).

It only reads meta tags and page text, sends nothing off your computer, and makes no
network requests: all data is bundled.

## Data and licence

Journal data from DOAJ (CC BY-SA 4.0) and OpenAlex (CC0). `data/` is therefore shared
under CC BY-SA 4.0.
