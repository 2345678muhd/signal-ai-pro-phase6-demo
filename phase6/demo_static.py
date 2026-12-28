"""One scan + static site build, for a free scheduled GitHub Actions run.

Run:  PHASE6_ALLOW_DELAYED=1 python3 -m phase6.demo_static
Writes docs/index.html and docs/data.json (GitHub Pages source).
Demo only. No orders, no EA, no AutoPilot, USOIL signal-only.
"""

from __future__ import annotations

import json
import os
import sys
import traceback

from . import demo_engine as engine
from . import demo_page
from . import demo_store as store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")


def main() -> int:
    store.init_db()
    try:
        summary = engine.scan_once(verbose=True)
        print("scan:", json.dumps(summary, default=str)[:1200], flush=True)
    except Exception:
        traceback.print_exc()
    try:
        st = engine.stats()
        scans = store.latest_scans()
    except Exception:
        traceback.print_exc()
        return 1
    os.makedirs(DOCS, exist_ok=True)
    page = demo_page.render_html()
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    data = {
        "generated_at": engine.iso_utc(int(__import__("time").time())),
        "stats": st,
        "scans": scans,
        "signals": store.all_signals()[:200],
        "waits": store.latest_waits(30),
    }
    with open(os.path.join(DOCS, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, default=str)
    with open(os.path.join(DOCS, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")
    print("wrote", os.path.join(DOCS, "index.html"), "signals:", st["signals_total"], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
