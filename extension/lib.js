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
  const TEXT_ISSN_RE =
    /\b(?:[ep]-?)?ISSN\b[^\d\n]{0,25}(\d{4}-\d{3}[\dXx])\b/gi;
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

  /** ISSNs on the page: meta tags first; visible text only if there are none. */
  function findIssns(doc) {
    const fromMeta = uniqueValid(issnsFromMeta(doc));
    if (fromMeta.length) return fromMeta;
    const body = doc.body;
    return uniqueValid(issnsFromText(body ? body.innerText || body.textContent : ""));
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
    issnsFromMeta, issnsFromText, findIssns,
    BADGES, badgeFor, formatPrice, describe,
  };
})();
