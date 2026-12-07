"""Screenshot every page of a built site (scripts/build-site.sh OUT_DIR) in light and dark,
at desktop and phone width, full page, and report any page wider than its viewport.

    .venv/bin/python scripts/shoot_site.py SITE_DIR SHOTS_DIR [--chromium PATH]

Playwright comes from requirements_screenshots.txt (README > Development).

Serves SITE_DIR on 127.0.0.1 for the run. --chromium (default /usr/bin/chromium if it
exists) skips Playwright's own browser download. Exits 1 if a page scrolls sideways.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import os
from pathlib import Path
import sys
import threading

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))  # check_site, also under python -I

from check_site import site_pages

WIDTHS = {"desktop": (1280, 800), "phone": (360, 740)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("site", type=Path)
    ap.add_argument("out", type=Path)
    default = "/usr/bin/chromium" if os.path.exists("/usr/bin/chromium") else None
    ap.add_argument("--chromium", default=default)
    args = ap.parse_args()
    site, out = args.site.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

    handler = functools.partial(Quiet, directory=site)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"

    wide = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chromium)
            try:
                for rel in (p.relative_to(site) for p in site_pages(site)):
                    path = str(rel).removesuffix("index.html")
                    slug = str(rel.with_suffix("")).replace("/", "_")
                    for scheme in ("light", "dark"):
                        for name, (w, h) in WIDTHS.items():
                            page = browser.new_page(
                                viewport={"width": w, "height": h}, color_scheme=scheme
                            )
                            page.goto(base + path, wait_until="networkidle")
                            scroll = page.evaluate("document.documentElement.scrollWidth")
                            if scroll > w:
                                wide.append(
                                    f"{rel} {scheme} {name}: {scroll}px wide in a {w}px viewport"
                                )
                            shot = out / f"{slug}-{scheme}-{name}.png"
                            page.screenshot(path=shot, full_page=True)
                            print(shot)
                            page.close()
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()

    for line in wide:
        print(f"FAIL {line}", file=sys.stderr)
    return 1 if wide else 0


if __name__ == "__main__":
    sys.exit(main())
