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

  // Sites such as IEEE Xplore build the page after it loads. If nothing is found
  // at first, watch the page for changes for this long and read it again.
  const WATCH_MS = 5000;
  const SETTLE_MS = 250;    // wait for a burst of changes to finish before reading

  let lastUrl = null;
  let observer = null;
  let stopTimer = null;
  let settleTimer = null;

  function send(msg) {
    chrome.runtime.sendMessage(msg).catch(() => {});
  }

  function report(issns) {
    // ieee: IEEE's journal number, for IEEE journal pages that show no ISSN.
    send({ type: "page-issns", issns, url: location.href,
           ieee: JournalScout.ieeePunumber(location.href) });
  }

  function stopWatching() {
    if (observer) observer.disconnect();
    observer = null;
    clearTimeout(stopTimer);
    clearTimeout(settleTimer);
    settleTimer = null;
  }

  function watch() {
    stopWatching();
    observer = new MutationObserver(() => {
      if (settleTimer) return;
      settleTimer = setTimeout(() => {
        settleTimer = null;
        const issns = JournalScout.findIssns(document);
        if (issns.length) {
          stopWatching();
          report(issns);
        }
      }, SETTLE_MS);
    });
    observer.observe(document.documentElement,
                     { childList: true, subtree: true, characterData: true });
    stopTimer = setTimeout(stopWatching, WATCH_MS);
  }

  function scan() {
    lastUrl = location.href;
    const issns = JournalScout.findIssns(document);
    // Sent even when empty, so the badge is cleared on pages with no ISSN.
    report(issns);
    if (issns.length) stopWatching();
    else watch();
  }
  window.__journalScoutScan = scan;

  scan();

  // Leaving the page: clear the badge, in case the next page is not read.
  window.addEventListener("pagehide", () => {
    stopWatching();
    send({ type: "page-left" });
  });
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
