"""Static checks on the Chrome extension. Run: python -m pytest tests/"""

import json
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"
MANIFEST = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))

# Chrome match pattern: scheme://host/path, host '*' or '*.domain' or 'domain'
PATTERN_RE = re.compile(r"^https://(\*\.)?[a-z0-9.-]+\.[a-z]{2,}/\*$")

JOURNAL_SITES = [
    "sciencedirect.com", "link.springer.com", "nature.com", "ieeexplore.ieee.org",
    "mdpi.com", "onlinelibrary.wiley.com", "tandfonline.com", "frontiersin.org",
    "journals.plos.org", "sagepub.com", "doaj.org",
]


def matches():
    return [m for cs in MANIFEST["content_scripts"] for m in cs["matches"]]


def test_name_is_journalscout():
    assert MANIFEST["name"] == "JournalScout"
    assert MANIFEST["action"]["default_title"] == "JournalScout"
    assert MANIFEST["homepage_url"] == "https://journalscout.app"
    root = EXT.parent
    files = [p for p in EXT.glob("*") if p.is_file()]
    files += [root / "README.md", root / "build_data.py", root / "lookup.py"]
    for p in files:
        text = p.read_text(encoding="utf-8").lower()
        assert not re.search(r"apc[ _-]?lens", text), f"old name left in {p.name}"
    # one shared JS object, defined in lib.js and used by the other scripts
    assert "var JournalScout = " in (EXT / "lib.js").read_text(encoding="utf-8")


def test_icons_are_pngs_of_the_right_size():
    import struct
    for size, path in MANIFEST["icons"].items():
        data = (EXT / path).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
        assert struct.unpack(">II", data[16:24]) == (int(size), int(size)), path


def test_manifest_v3():
    assert MANIFEST["manifest_version"] == 3
    assert MANIFEST["background"]["service_worker"] == "background.js"


def test_content_script_only_on_journal_sites():
    ms = matches()
    for m in ms:
        assert PATTERN_RE.match(m), f"bad or too broad match pattern: {m}"
    assert "<all_urls>" not in ms
    assert not MANIFEST.get("host_permissions")         # no all-sites access
    hosts = {m.split("://")[1].split("/")[0].removeprefix("*.") for m in ms}
    assert hosts == set(JOURNAL_SITES)


def test_permissions_are_minimal():
    # activeTab + scripting: read the current page when the icon is clicked (OJS etc.)
    assert set(MANIFEST["permissions"]) == {"storage", "activeTab", "scripting"}


def test_referenced_files_exist():
    files = [MANIFEST["background"]["service_worker"], MANIFEST["action"]["default_popup"]]
    files += [js for cs in MANIFEST["content_scripts"] for js in cs["js"]]
    files += list(MANIFEST["icons"].values()) + list(MANIFEST["action"]["default_icon"].values())
    html = (EXT / "popup.html").read_text(encoding="utf-8")
    files += re.findall(r'(?:src|href)="([^":]+)"', html)
    for f in files:
        assert (EXT / f).exists(), f"missing extension file: {f}"


def test_popup_injects_the_content_script_files():
    popup = (EXT / "popup.js").read_text(encoding="utf-8")
    assert 'files: ["lib.js", "content.js"]' in popup
    assert MANIFEST["content_scripts"][0]["js"] == ["lib.js", "content.js"]


def test_no_sjr_data_bundled():
    # SCImago allows links but not its data: no SJR fields in the build or extension
    root = EXT.parent
    for p in [root / "build_data.py", *EXT.glob("*.js")]:
        text = p.read_text(encoding="utf-8").lower()
        assert not re.search(r"\bsjr[_ ]?(score|rank|quartile|index)|\bquartile\b", text), p.name
    popup = (EXT / "popup.js").read_text(encoding="utf-8")
    assert "journalLinks" in popup
