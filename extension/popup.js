/* JournalScout popup: shows the result for the current tab, and an ISSN search.
 * All journal data is inserted with textContent, never as HTML. */

const resultEl = document.getElementById("result");
const form = document.getElementById("search");
const input = document.getElementById("issn");
const errorEl = document.getElementById("search-error");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function showMessage(...lines) {
  resultEl.replaceChildren(...lines.map((t) => el("p", "muted", t)));
}

function link(text, href, className, title) {
  const a = el("a", className, text);
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener";
  if (title) a.title = title;
  return a;
}

/** "Journal website · View on SCImago · Check Scopus status" */
function linksRow(issn, website) {
  const items = [];
  if (website) items.push(link("Journal website", website));
  if (issn) {
    for (const l of JournalScout.journalLinks(issn)) items.push(link(l.text, l.href, "", l.title));
  }
  const row = el("p", "links");
  items.forEach((a, i) => row.append(...(i ? [" · ", a] : [a])));
  if (issn) row.append(" ", copyButton(issn));
  return row;
}

/** Copies text to the clipboard. The popup has focus after a click, so the
 *  Clipboard API works without the clipboardWrite permission; execCommand is
 *  the fallback for older Chrome. */
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (e) {
    const area = el("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  }
}

/** Small button that copies the ISSN (e.g. to paste into Scopus Sources). */
function copyButton(issn) {
  const button = el("button", "copy", "Copy ISSN");
  button.type = "button";
  button.title = `Copy ${issn}`;
  let timer;
  button.addEventListener("click", async () => {
    const ok = await copyText(issn);
    button.textContent = ok ? "Copied" : "Copy failed";
    clearTimeout(timer);
    timer = setTimeout(() => { button.textContent = "Copy ISSN"; }, 1500);
  });
  return button;
}

/** Render a shard record (short keys). */
function showRecord(rec, foundIssn) {
  const { line, note } = JournalScout.describe(rec);
  const badge = JournalScout.badgeFor(rec.s);

  const pill = el("span", "pill", badge.text);
  pill.style.background = badge.color;
  pill.style.color = badge.textColor;
  const status = el("p", "status");
  status.append(pill, " ", el("span", "", line));

  const issns = (rec.i || [foundIssn]).join(", ");
  const parts = [el("p", "journal", rec.t || "Untitled journal")];
  if (rec.p) parts.push(el("p", "publisher", rec.p));
  parts.push(el("p", "issn", `ISSN ${issns}`), status);
  if (note) parts.push(el("p", "note", note));
  const website = rec.w && /^https?:\/\//i.test(rec.w) ? rec.w : null;
  parts.push(linksRow(foundIssn || (rec.i && rec.i[0]), website));
  resultEl.replaceChildren(...parts);
}

function showNotFound(issns) {
  showMessage(
    `ISSN ${issns.join(", ")} is not in the JournalScout data.`,
    "Check the journal's website for fees.",
  );
  resultEl.append(linksRow(issns[0], null));
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const getState = (tabId) => chrome.runtime.sendMessage({ type: "get-tab", tabId });

/** Read a page the content script has not (yet) read: any site outside the
 *  journal sites in manifest.json, e.g. an OJS journal. Clicking the icon gives
 *  the extension access to this one tab (activeTab), so no site list is needed. */
async function readTab(tab) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId: tab.id }, files: ["lib.js", "content.js"],
    });
  } catch (e) {
    return null;   // chrome:// pages, the Chrome Web Store, PDFs...
  }
  // content.js reports to the service worker; wait for its result.
  for (let i = 0; i < 20; i++) {
    await sleep(100);
    const state = await getState(tab.id);
    if (state && (!tab.url || state.url === tab.url)) return state;
  }
  return null;
}

async function showCurrentTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab) return showMessage("No page open.");
  let state = await getState(tab.id);
  if (!state || (tab.url && state.url !== tab.url)) state = await readTab(tab);
  if (!state) {
    return showMessage("JournalScout can't read this page.", "Look up an ISSN below.");
  }
  if (state.record) return showRecord(state.record, state.issn);
  if (state.issns.length) return showNotFound(state.issns);
  showMessage("No ISSN found on this page.", "Look up an ISSN below.");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const issn = JournalScout.normIssn(input.value);
  if (!issn) {
    errorEl.textContent = "Enter a valid ISSN, like 1932-6203.";
    errorEl.hidden = false;
    return;
  }
  errorEl.hidden = true;
  input.value = issn;
  const res = await chrome.runtime.sendMessage({ type: "lookup", issn });
  if (res && res.record) showRecord(res.record, issn);
  else showNotFound([issn]);
});

async function showBuildDate() {
  try {
    const meta = await (await fetch(chrome.runtime.getURL("data/meta.json"))).json();
    if (meta.built) document.getElementById("built").textContent = ` · updated ${meta.built}`;
  } catch (e) {
    /* data not copied in yet: leave the footer as is */
  }
}

showCurrentTab();
showBuildDate();
