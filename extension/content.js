/* JournalScout content script: find the journal's ISSNs and tell the service worker.
 * lib.js is loaded first, which defines JournalScout. Chrome injects both on the
 * journal sites listed in manifest.json; the popup injects them on any other
 * page when the user clicks the icon (e.g. OJS journals on university sites). */

(() => {
  // Injected a second time (popup on a page already read): just read it again.
  if (window.__journalScoutScan) {
    window.__journalScoutScan();
    return;
  }

  let lastUrl = null;

  function send(msg) {
    chrome.runtime.sendMessage(msg).catch(() => {});
  }

  function scan() {
    lastUrl = location.href;
    // Sent even when empty, so the badge is cleared on pages with no ISSN.
    send({ type: "page-issns", issns: JournalScout.findIssns(document), url: location.href });
  }
  window.__journalScoutScan = scan;

  scan();

  // Leaving the page: clear the badge, in case the next page is not read.
  window.addEventListener("pagehide", () => send({ type: "page-left" }));
  // Back/forward cache: the page is shown again without reloading.
  window.addEventListener("pageshow", (e) => { if (e.persisted) scan(); });

  // Single-page sites change the URL without reloading the content script.
  // Check now and then; when the URL changes, wait for the new page to render.
  setInterval(() => {
    if (location.href !== lastUrl) {
      lastUrl = location.href;
      setTimeout(scan, 1000);
    }
  }, 1500);
})();
