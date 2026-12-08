/* Loads each fixture page in an iframe, runs the real lib.js + content.js in it
 * (with a stand-in for chrome.runtime.sendMessage), and records every message the
 * content script sends. Writes the results as JSON into #result.
 *   runner.html?pages=a,b,c&wait=9000 */

const params = new URLSearchParams(location.search);
const PAGES = (params.get("pages") || "").split(",").filter(Boolean);
const WAIT_MS = Number(params.get("wait") || 9000);

function addScript(doc, src) {
  return new Promise((resolve, reject) => {
    const s = doc.createElement("script");
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error(`could not load ${src}`));
    doc.head.append(s);
  });
}

async function runPage(name) {
  const messages = [];
  const frame = document.createElement("iframe");
  frame.style.cssText = "width:800px;height:300px";
  await new Promise((resolve) => {
    frame.onload = resolve;
    frame.src = `/tests/fixtures/pages/${name}.html`;
    document.body.append(frame);
  });
  const win = frame.contentWindow;
  win.chrome = {
    runtime: {
      sendMessage: async (msg) => { messages.push({ ...msg, url: undefined }); },
    },
  };
  await addScript(win.document, "/extension/lib.js");
  await addScript(win.document, "/extension/content.js");
  return messages;
}

(async () => {
  const out = { pages: {}, unit: {} };
  try {
    const L = JournalScout;
    out.unit.ieeePunumber = {
      journal: L.ieeePunumber("https://ieeexplore.ieee.org/xpl/RecentIssue.jsp?punumber=6287639"),
      about: L.ieeePunumber("https://ieeexplore.ieee.org/xpl/aboutJournal.jsp?punumber=6287639"),
      article: L.ieeePunumber("https://ieeexplore.ieee.org/document/10849561"),
      other_site: L.ieeePunumber("https://example.com/x?punumber=6287639"),
      not_a_number: L.ieeePunumber("https://ieeexplore.ieee.org/xpl/x?punumber=abc"),
      bad_url: L.ieeePunumber("not a url"),
    };
    out.unit.journalLinks = L.journalLinks("2520-0313");
    const runs = PAGES.map(async (name) => [name, await runPage(name)]);
    const results = await Promise.all(runs);
    await new Promise((r) => setTimeout(r, WAIT_MS));   // let the 5 s watch run out
    for (const [name, messages] of results) out.pages[name] = messages;
  } catch (e) {
    out.error = String((e && e.stack) || e);
  }
  document.getElementById("result").textContent = JSON.stringify(out);
})();
