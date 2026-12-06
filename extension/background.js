/* JournalScout service worker: looks up ISSNs in the bundled shards and sets the
 * toolbar badge per tab. Per-tab results live in chrome.storage.session, because
 * Chrome can stop the service worker at any time (the shard cache is rebuilt). */

importScripts("lib.js");

let metaPromise = null;          // data/meta.json
const shardCache = new Map();    // "19" -> Promise<shard | null>

function getMeta() {
  if (!metaPromise) {
    metaPromise = fetch(chrome.runtime.getURL("data/meta.json"))
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null);
  }
  return metaPromise;
}

let ieeePromise = null;          // data/ieee.json: IEEE journal number -> ISSN

function getIeeeMap() {
  if (!ieeePromise) {
    ieeePromise = getMeta().then(async (meta) => {
      if (!meta || !meta.ieee_journals) return {};   // map not built yet
      const r = await fetch(chrome.runtime.getURL("data/ieee.json"));
      return r.ok ? r.json() : {};
    }).catch(() => ({}));
  }
  return ieeePromise;
}

async function loadShard(key) {
  if (!shardCache.has(key)) {
    shardCache.set(key, (async () => {
      const meta = await getMeta();
      // Only fetch shards that exist; a missing file would log an error.
      if (!meta || !meta.shards.includes(key)) return null;
      try {
        const r = await fetch(chrome.runtime.getURL(`data/shards/${key}.json`));
        return r.ok ? await r.json() : null;
      } catch (e) {
        return null;
      }
    })());
  }
  return shardCache.get(key);
}

/** First ISSN in the list that is in the data -> {issn, record}; else null. */
async function lookup(issns) {
  for (const issn of issns) {
    const shard = await loadShard(JournalScout.shardKey(issn));
    if (shard && issn in shard.i) {
      return { issn, record: shard.j[shard.i[issn]] };
    }
  }
  return null;
}

// ---------------------------------------------------------------- badge

async function setBadge(tabId, status) {
  if (status === null) {
    await chrome.action.setBadgeText({ tabId, text: "" });
    return;
  }
  const b = JournalScout.badgeFor(status);
  await chrome.action.setBadgeText({ tabId, text: b.text });
  await chrome.action.setBadgeBackgroundColor({ tabId, color: b.color });
  if (chrome.action.setBadgeTextColor) {        // Chrome 110+
    await chrome.action.setBadgeTextColor({ tabId, color: b.textColor });
  }
}

// ---------------------------------------------------------------- tab state

const tabKey = (tabId) => `tab:${tabId}`;

/** State for a tab: the page URL it was read from, the ISSNs, and the match.
 *  ieee: IEEE journal number, used only when the page shows no ISSN. */
async function handlePage(tabId, issns, url, ieee) {
  let clean = (Array.isArray(issns) ? issns : [])
    .map(JournalScout.normIssn).filter(Boolean);
  if (!clean.length && typeof ieee === "string" && /^\d{1,10}$/.test(ieee)) {
    const mapped = JournalScout.normIssn((await getIeeeMap())[ieee]);
    if (mapped) clean = [mapped];
  }
  const hit = clean.length ? await lookup(clean) : null;
  const state = { url: url || null, issns: clean,
                  issn: hit ? hit.issn : null, record: hit ? hit.record : null };
  await chrome.storage.session.set({ [tabKey(tabId)]: state });
  // No ISSN on the page: no badge. ISSN not in the data: grey "?".
  await setBadge(tabId, clean.length ? (hit ? hit.record.s : "not_found") : null);
}

// A page can report twice in quick succession (nothing yet, then the ISSN once
// the page has loaded). Handle each tab's updates one at a time, in order, so a
// slower earlier update can't overwrite a later one.
const tabQueues = new Map();
function inOrder(tabId, task) {
  const next = (tabQueues.get(tabId) || Promise.resolve()).then(task, task);
  tabQueues.set(tabId, next.catch(() => {}));
  return next;
}

async function clearTab(tabId) {
  await chrome.storage.session.remove(tabKey(tabId));
  await setBadge(tabId, null).catch(() => {});   // tab may be gone
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  // From the content script, about its own tab (top frame only).
  if (sender.tab) {
    if (sender.frameId !== 0) return false;
    const tabId = sender.tab.id;
    if (msg.type === "page-issns") inOrder(tabId, () => handlePage(tabId, msg.issns, msg.url, msg.ieee));
    if (msg.type === "page-left") inOrder(tabId, () => clearTab(tabId));
    return false;
  }
  // From the popup (an extension page, not a tab).
  if (msg.type === "get-tab") {
    chrome.storage.session.get(tabKey(msg.tabId))
      .then((got) => sendResponse(got[tabKey(msg.tabId)] || null));
    return true;   // async response
  }
  if (msg.type === "lookup") {
    const issn = JournalScout.normIssn(msg.issn);
    (issn ? lookup([issn]) : Promise.resolve(null))
      .then((hit) => sendResponse({ issn, record: hit ? hit.record : null }));
    return true;
  }
  return false;
});

// The tab's URL changed on a journal site (Chrome only reports URLs for sites the
// extension can read): forget the old result until the content script reports.
// Leaving for any other site is handled by the content script's "page-left".
// Not on "loading": that also fires when iframes such as ads load.
chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.url) inOrder(tabId, () => clearTab(tabId));
});
chrome.tabs.onRemoved.addListener((tabId) => {
  tabQueues.delete(tabId);
  chrome.storage.session.remove(tabKey(tabId));
});
