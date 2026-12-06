"""
Copy the built data into the extension: data/meta.json, data/ieee.json and
data/shards/*.json -> extension/data/. Run after build_data.py, then reload the
extension.

Usage:
    python copy_data.py
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def copy_data(src=ROOT / "data", dst=ROOT / "extension" / "data"):
    src, dst = Path(src), Path(dst)
    meta = src / "meta.json"
    shards = sorted((src / "shards").glob("*.json"))
    if not meta.exists() or not shards:
        sys.exit(f"ERROR: no meta.json or shards in {src}. Run build_data.py first.")

    (dst / "shards").mkdir(parents=True, exist_ok=True)
    for old in (dst / "shards").glob("*.json"):   # drop shards from an earlier build
        old.unlink()
    shutil.copy2(meta, dst / "meta.json")
    ieee = src / "ieee.json"      # IEEE journal number -> ISSN (may be empty)
    if ieee.exists():
        shutil.copy2(ieee, dst / "ieee.json")
    for s in shards:
        shutil.copy2(s, dst / "shards" / s.name)

    size = sum(p.stat().st_size for p in dst.rglob("*.json")) / 1e6
    print(f"Copied meta.json and {len(shards)} shards to {dst} ({size:.1f} MB)")
    return len(shards)


if __name__ == "__main__":
    copy_data()
