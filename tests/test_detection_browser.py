"""Runs the extension's page reading (lib.js + content.js) on the fixture pages in
tests/fixtures/pages/, in headless Chrome or Edge. Skipped if neither is installed.

Run: python -m pytest tests/
"""

import functools
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# page -> ISSNs the content script should report in the end
EXPECTED = {
    # Springer
    "springer_journal": ["0941-0643", "1433-3058"],        # structured data
    "springer_journal_text": ["1433-3058", "0941-0643"],   # <dt>/<dd> text only
    "springer_article": ["1433-3058"],                     # meta tags win
    # IEEE Xplore
    "ieee_article": ["2169-3536"],          # xplGlobal.document.metadata
    "ieee_article_late": ["2169-3536"],     # rendered 1.5 s after load
    "ieee_about": ["2169-3536"],            # label and number in separate divs
    "ieee_journal": [],                     # no ISSN on the page (journal number map)
    # limits and earlier cases
    "too_late": [],                         # appears after the 5 s watch
    "script_only": [],                      # ISSN only in script code
    "label_too_far": [],
    "meta_beats_text": ["2045-2322"],
    "text_same_line": ["1746-8094", "1746-8108"],
    "hidden_text": [],
    "bad_check_digit": [],
    "dc_identifier": ["2596-092X"],
}


def find_browser():
    candidates = [
        os.environ.get("CHROME_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chrome"),
    ]
    return next((c for c in candidates if c and Path(c).exists()), None)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    browser = find_browser()
    if not browser:
        pytest.skip("Chrome or Edge not found (set CHROME_PATH to run these tests)")
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = (f"http://127.0.0.1:{server.server_port}/tests/browser/runner.html"
               f"?pages={','.join(EXPECTED)}&wait=9000")
        profile = tmp_path_factory.mktemp("chrome-profile")
        proc = subprocess.run(
            [browser, "--headless=new", f"--user-data-dir={profile}", "--no-first-run",
             "--virtual-time-budget=30000", "--dump-dom", url],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
    finally:
        server.shutdown()
    m = re.search(r'<pre id="result">(.*?)</pre>', proc.stdout, re.S)
    assert m, f"no result from the browser:\n{proc.stdout[-500:]}\n{proc.stderr[-1500:]}"
    data = json.loads(html.unescape(m.group(1)))
    assert "error" not in data, data["error"]
    return data


@pytest.mark.parametrize("page", EXPECTED)
def test_page(results, page):
    messages = results["pages"][page]
    assert messages, f"{page}: content script sent nothing"
    assert all(m["type"] == "page-issns" for m in messages)
    assert messages[-1]["issns"] == EXPECTED[page]


def test_late_page_is_read_again(results):
    # first report: nothing yet; then the ISSN once the page has rendered
    issns = [m["issns"] for m in results["pages"]["ieee_article_late"]]
    assert issns == [[], ["2169-3536"]]


def test_watch_stops_after_found(results):
    # pages found at once report once (no extra reports from the observer)
    assert len(results["pages"]["ieee_article"]) == 1
    assert len(results["pages"]["too_late"]) == 1


def test_ieee_journal_number(results):
    assert results["unit"]["ieeePunumber"] == {
        "journal": "6287639", "about": "6287639", "article": None,
        "other_site": None, "not_a_number": None, "bad_url": None,
    }


def test_journal_links(results):
    links = {l["text"]: l["href"] for l in results["unit"]["journalLinks"]}
    assert links == {
        "View on SCImago": "https://www.scimagojr.com/journalsearch.php?q=2520-0313",
        "Check Scopus status": "https://www.scopus.com/sources.uri",
    }
