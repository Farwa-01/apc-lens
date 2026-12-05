/* APC Lens popup: shows the result for the current tab, and an ISSN search.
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

/** Render a shard record (short keys). */
function showRecord(rec, foundIssn) {
  const { line, note } = APCLens.describe(rec);
  const badge = APCLens.badgeFor(rec.s);

  const pill = el("span", "pill", badge.text);
  pill.style.background = badge.color;
  pill.style.color = badge.textColor;
  const status = el("p", "status");
  status.append(pill, el("span", "", line));

  const issns = (rec.i || [foundIssn]).join(", ");
  const parts = [el("p", "journal", rec.t || "Untitled journal")];
  if (rec.p) parts.push(el("p", "publisher", rec.p));
  parts.push(el("p", "issn", `ISSN ${issns}`), status);
  if (note) parts.push(el("p", "note", note));
  if (rec.w && /^https?:\/\//i.test(rec.w)) {
    const a = el("a", "site", "Journal website");
    a.href = rec.w;
    a.target = "_blank";
    a.rel = "noopener";
    parts.push(a);
  }
  resultEl.replaceChildren(...parts);
}

function showNotFound(issns) {
  showMessage(
    `ISSN ${issns.join(", ")} is not in the APC Lens data.`,
    "Check the journal's website for fees.",
  );
}

async function showCurrentTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab) return showMessage("No page open.");
  const state = await chrome.runtime.sendMessage({ type: "get-tab", tabId: tab.id });
  if (!state) {
    return showMessage(
      "This page has not been checked.",
      "If it was open before APC Lens was installed, reload it. Or look up an ISSN below.",
    );
  }
  if (state.record) return showRecord(state.record, state.issn);
  if (state.issns.length) return showNotFound(state.issns);
  showMessage("No ISSN found on this page.", "Look up an ISSN below.");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const issn = APCLens.normIssn(input.value);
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
