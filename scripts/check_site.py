"""Check a built copy of the site (scripts/build-site.sh OUT_DIR) before it ships.

    python3 scripts/check_site.py OUT_DIR [--vnu PATH]

- Every HTML page and style.css pass the W3C Nu validator (vnu) with no errors.
  --vnu, or $VNU, names the validator: the native `vnu` binary or `vnu.jar` (run with java).
- Every <script type="application/ld+json"> block parses as JSON.
- Every internal link and image resolves to a built file, and every #fragment to an id
  on its target page. Links to the site's own absolute URL count as internal.
- Every sitemap <loc> is a built page, and robots.txt names the sitemap.

Exits 1 on any failure. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

SITE = "https://kombuchelada.github.io/ha-verizon-fios-router/"
SKIP_PAGES = {"google7c70f79086bb94b9.html"}  # Search Console token, not a page


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.json_ld: list[str] = []
        self._in_ld = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        for attr in ("href", "src"):
            if a.get(attr):
                self.links.append(a[attr])
        if tag == "meta" and (a.get("property") or a.get("name")) in ("og:url", "og:image", "twitter:image"):
            self.links.append(a["content"])
        self._in_ld = tag == "script" and a.get("type") == "application/ld+json"

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_ld = False

    def handle_data(self, data: str) -> None:
        if self._in_ld:
            self.json_ld.append(data)


def target_file(root: Path, url: str) -> Path:
    """Built file a site URL path points at."""
    rel = unquote(urlsplit(url).path)[len(urlsplit(SITE).path) :]
    path = root / rel
    return path / "index.html" if rel == "" or rel.endswith("/") else path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("site", type=Path, help="built site directory")
    ap.add_argument("--vnu", default=os.environ.get("VNU"), help="vnu binary or vnu.jar")
    args = ap.parse_args()
    root: Path = args.site.resolve()
    failures: list[str] = []

    pages = sorted(p for p in root.rglob("*.html") if p.name not in SKIP_PAGES)
    parsed: dict[Path, Page] = {}
    for page in pages:
        p = Page()
        p.feed(page.read_text(encoding="utf-8"))
        parsed[page] = p

    # JSON-LD
    for page, p in parsed.items():
        for i, block in enumerate(p.json_ld):
            try:
                data = json.loads(block)
            except json.JSONDecodeError as err:
                failures.append(f"{page.relative_to(root)}: JSON-LD block {i + 1}: {err}")
            else:
                print(f"JSON-LD ok: {page.relative_to(root)} block {i + 1} ({data.get('@type')})")

    # Internal links
    checked = 0
    for page, p in parsed.items():
        page_url = SITE + str(page.relative_to(root)).removesuffix("index.html")
        for link in p.links:
            url = urljoin(page_url, link)
            if not url.startswith(SITE):
                continue
            checked += 1
            file = target_file(root, url)
            if not file.is_file():
                failures.append(f"{page.relative_to(root)}: {link} -> missing {file.relative_to(root)}")
                continue
            frag = urlsplit(url).fragment
            if frag and file.suffix == ".html":
                if file not in parsed:
                    target = Page()
                    target.feed(file.read_text(encoding="utf-8"))
                    parsed[file] = target
                if frag not in parsed[file].ids:
                    failures.append(f"{page.relative_to(root)}: {link} -> no id {frag!r}")
    print(f"Internal links checked: {checked}")

    # Sitemap and robots
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    for loc in ET.parse(root / "sitemap.xml").getroot().findall("s:url/s:loc", ns):
        if not (loc.text or "").startswith(SITE) or not target_file(root, loc.text).is_file():
            failures.append(f"sitemap.xml: {loc.text} is not a built page")
    if f"Sitemap: {SITE}sitemap.xml" not in (root / "robots.txt").read_text():
        failures.append("robots.txt: no Sitemap line for sitemap.xml")

    # vnu
    if not args.vnu:
        failures.append("no validator: pass --vnu or set VNU")
    else:
        cmd = ["java", "-jar", args.vnu] if args.vnu.endswith(".jar") else [args.vnu]
        cmd += ["--errors-only", "--also-check-css", *map(str, pages), str(root / "style.css")]
        result = subprocess.run(cmd, capture_output=True, text=True)
        out = (result.stdout + result.stderr).strip()
        if result.returncode != 0:
            failures.append(f"vnu:\n{out}")
        else:
            print(f"vnu: no errors in {len(pages)} pages and the stylesheet")

    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
