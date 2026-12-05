/* APC Lens content script: find the journal's ISSNs and tell the service worker.
 * lib.js is loaded first (see manifest.json), which defines APCLens. */

(() => {
  let lastUrl = null;

  function scan() {
    lastUrl = location.href;
    const issns = APCLens.findIssns(document);
    // Sent even when empty, so the badge is cleared on pages with no ISSN.
    chrome.runtime.sendMessage({ type: "page-issns", issns }).catch(() => {});
  }

  scan();

  // Single-page sites change the URL without reloading the content script.
  // Check now and then; when the URL changes, wait for the new page to render.
  setInterval(() => {
    if (location.href !== lastUrl) {
      lastUrl = location.href;
      setTimeout(scan, 1000);
    }
  }, 1500);
})();
