/* JournalScout: shared helpers.
 * Loaded by the content script (before content.js), the service worker
 * (importScripts) and the popup (<script>). No Chrome APIs in here. */

var JournalScout = (() => {
  // ---------------------------------------------------------------- ISSNs

  /** True if the 8-character ISSN (no hyphen) has a valid check digit. */
  function checkDigitOk(eight) {
    let sum = 0;
    for (let i = 0; i < 7; i++) sum += Number(eight[i]) * (8 - i);
    const check = (11 - (sum % 11)) % 11;
    return eight[7].toUpperCase() === (check === 10 ? "X" : String(check));
  }

  /** '1932 6203', '19326203', 'ISSN: 1932-6203' -> '1932-6203'; invalid -> null. */
  function normIssn(text) {
    const m = /\b(\d{4})[-\s]?(\d{3}[\dXx])\b/.exec(String(text || ""));
    if (!m) return null;
    const eight = m[1] + m[2].toUpperCase();
    return checkDigitOk(eight) ? `${m[1]}-${m[2].toUpperCase()}` : null;
  }

  /** Shard file name for an ISSN: '1932-6203' -> '19'. */
  function shardKey(issn) {
    return issn.slice(0, 2);
  }

  const META_NAMES = new Set([
    "citation_issn", "prism.issn", "prism.eissn", "dc.identifier",
  ]);
  // dc.identifier often holds a DOI or URL, so accept only a bare ISSN there.
  const DC_ISSN_RE = /^\s*(?:urn:)?(?:issn:?\s*)?(\d{4}-?\d{3}[\dXx])\s*$/i;
  // "ISSN 1234-5678", "eISSN: 1234-5678", "ISSN (Online) 1234-5678" ...
  // The label and number may sit in separate elements (Springer's <dt>/<dd>,
  // IEEE's <div>s), which puts a line break between them in the page text.
  const TEXT_ISSN_RE =
    /\b(?:[ep]-?)?ISSN\b[^\d]{0,25}?(\d{4}-\d{3}[\dXx])\b/gi;
  const MAX_TEXT = 500000;
  const MAX_ISSNS = 10;

  function issnsFromMeta(doc) {
    const out = [];
    for (const el of doc.querySelectorAll("meta[name], meta[property]")) {
      const name = (el.getAttribute("name") || el.getAttribute("property") || "")
        .trim().toLowerCase();
      if (!META_NAMES.has(name)) continue;
      const content = el.getAttribute("content") || "";
      if (name === "dc.identifier") {
        const scheme = (el.getAttribute("scheme") || "").toLowerCase();
        const m = DC_ISSN_RE.exec(content);
        if (!m && !scheme.includes("issn")) continue;
        out.push(normIssn(m ? m[1] : content));
      } else {
        out.push(normIssn(content));
      }
    }
    return out;
  }

  /** schema.org structured data: <script type="application/ld+json"> with an
   *  "issn" key (string or list), e.g. Springer journal pages. */
  function issnsFromJsonLd(doc) {
    const out = [];
    const walk = (value, depth) => {
      if (depth > 8 || !value || typeof value !== "object") return;
      if (Array.isArray(value)) {
        for (const v of value) walk(v, depth + 1);
        return;
      }
      for (const [key, v] of Object.entries(value)) {
        if (key.toLowerCase() === "issn") {
          for (const s of [].concat(v)) out.push(normIssn(s));
        } else {
          walk(v, depth + 1);
        }
      }
    };
    for (const s of doc.querySelectorAll('script[type="application/ld+json"]')) {
      try {
        walk(JSON.parse(s.textContent), 0);
      } catch (e) {
        /* not valid JSON: skip */
      }
    }
    return out;
  }

  /** IEEE Xplore article pages: the ISSNs are only in an inline script,
   *  xplGlobal.document.metadata = {..., "issn":[{"format":"Electronic ISSN",
   *  "value":"2169-3536"}], ...}. Content scripts cannot read page variables,
   *  so read the script's text. */
  function issnsFromIeee(doc) {
    const out = [];
    for (const s of doc.querySelectorAll("script:not([src])")) {
      const text = s.textContent;
      if (!text.includes("xplGlobal.document.metadata")) continue;
      const list = /"issn"\s*:\s*\[([^\]]*)\]/.exec(text);
      if (!list) continue;
      for (const m of list[1].matchAll(/"value"\s*:\s*"([^"]+)"/g)) out.push(normIssn(m[1]));
    }
    return out;
  }

  /** IEEE Xplore journal pages (RecentIssue.jsp?punumber=6287639 ...) show no
   *  ISSN at all, only IEEE's own journal number. Returns it, or null. */
  function ieeePunumber(url) {
    try {
      const u = new URL(url);
      if (u.hostname !== "ieeexplore.ieee.org") return null;
      const p = u.searchParams.get("punumber");
      return p && /^\d{1,10}$/.test(p) ? p : null;
    } catch (e) {
      return null;
    }
  }

  function issnsFromText(text) {
    const out = [];
    for (const m of String(text || "").slice(0, MAX_TEXT).matchAll(TEXT_ISSN_RE)) {
      out.push(normIssn(m[1]));
    }
    return out;
  }

  function uniqueValid(list) {
    return [...new Set(list.filter(Boolean))].slice(0, MAX_ISSNS);
  }

  /** ISSNs on the page. Sources in order, first one with a result wins:
   *  meta tags, structured data, IEEE's page data, then the visible text
   *  (last, because text can also hold ISSNs of other journals, e.g. citations). */
  function findIssns(doc) {
    for (const source of [issnsFromMeta, issnsFromJsonLd, issnsFromIeee]) {
      const found = uniqueValid(source(doc));
      if (found.length) return found;
    }
    return uniqueValid(issnsFromText(visibleText(doc)));
  }

  /** The page's visible text. An empty string is a real answer (nothing rendered
   *  yet): falling back to textContent then would read <script> and hidden text. */
  function visibleText(doc) {
    const body = doc.body;
    if (!body) return "";
    return typeof body.innerText === "string" ? body.innerText : body.textContent || "";
  }

  // ---------------------------------------------------------------- links

  /** Outside pages about a journal. Links only: SCImago does not allow its SJR
   *  data to be bundled, so nothing from SCImago or Scopus is stored or shown.
   *  Scopus has no public search-by-ISSN URL, so that link opens its free
   *  Sources page, where the ISSN can be pasted. */
  function journalLinks(issn) {
    const q = encodeURIComponent(issn);
    return [
      { text: "View on SCImago",
        href: `https://www.scimagojr.com/journalsearch.php?q=${q}` },
      { text: "Check Scopus status",
        href: "https://www.scopus.com/sources.uri",
        title: `Search for ISSN ${issn} on Scopus Sources` },
    ];
  }

  // ---------------------------------------------------------------- display

  const BADGES = {
    free:         { text: "FREE", color: "#1a7f37", textColor: "#ffffff" },
    free_fees:    { text: "FEE",  color: "#d4a72c", textColor: "#000000" },
    apc:          { text: "$",    color: "#d4a72c", textColor: "#000000" },
    subscription: { text: "SUB",  color: "#0969da", textColor: "#ffffff" },
    unknown:      { text: "?",    color: "#6e7781", textColor: "#ffffff" },
  };

  /** Badge for a status; anything else (incl. not found) gets the grey "?". */
  function badgeFor(status) {
    return BADGES[status] || BADGES.unknown;
  }

  function formatPrice(amount, currency) {
    if (amount === undefined || amount === null) return null;
    try {
      return new Intl.NumberFormat("en", {
        style: "currency", currency, maximumFractionDigits: 0,
      }).format(amount);
    } catch (e) {
      return `${amount} ${currency || ""}`.trim();
    }
  }

  /** Best single price: DOAJ/OpenAlex listed price, else OpenAlex's USD price. */
  function priceOf(rec) {
    if (rec.a !== undefined) return formatPrice(rec.a, rec.c);
    if (rec.u !== undefined) return formatPrice(rec.u, "USD");
    return null;
  }

  /** Plain-language status for a shard record (short keys).
   *  Returns {line, note}: one status line and an optional explanation. */
  function describe(rec) {
    const price = priceOf(rec);
    switch (rec.s) {
      case "free":
        return { line: "Free to publish",
                 note: "No article processing charge (APC) and no other author fees." };
      case "free_fees":
        return { line: "No APC, but other author fees",
                 note: "The journal charges no APC but has other fees, such as submission or page charges." };
      case "apc": {
        let note = "Fully open access: authors pay to publish.";
        if (rec.c && rec.c !== "USD" && rec.u) {
          note += ` About ${formatPrice(rec.u, "USD")} according to OpenAlex.`;
        }
        return { line: price ? `Charges an APC: ${price}` : "Charges an APC (amount not listed)",
                 note };
      }
      case "subscription":
        return { line: price
                   ? `Free via subscription route · Optional open-access fee: ${price}`
                   : "Free via subscription route",
                 note: "Not fully open access. You can publish without paying; the fee only makes your article open access." };
      default:
        return { line: "Open access, fee not listed: check the journal's site",
                 note: "" };
    }
  }

  return {
    checkDigitOk, normIssn, shardKey,
    issnsFromMeta, issnsFromJsonLd, issnsFromIeee, issnsFromText, findIssns,
    ieeePunumber, journalLinks,
    BADGES, badgeFor, formatPrice, describe,
  };
})();
