"""Check a built copy of the site (scripts/build-site.sh OUT_DIR) before it ships.

    python3 scripts/check_site.py OUT_DIR [--vnu PATH] [--readme README.md ...]

- Every HTML page and stylesheet pass the W3C Nu validator (vnu) with no errors.
  --vnu, or $VNU, names the validator: the native `vnu` binary or `vnu.jar` (run with java).
- Every <script type="application/ld+json"> block parses as JSON.
- Every internal link and image resolves to a built file, and every #fragment to an id
  on its target page. Links to the site's own absolute URL count as internal.
- Every sitemap <loc> is a built page, and robots.txt names the sitemap.
- Each --readme Markdown file's links resolve as GitHub renders them: relative paths to repo
  files, #fragments to heading anchors, and links to the site to built files and ids.

Exits 1 on any failure. Standard library only.
"""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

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
        if tag == "meta" and (a.get("property") or a.get("name")) in (
            "og:url",
            "og:image",
            "twitter:image",
        ):
            self.links.append(a["content"])
        self._in_ld = tag == "script" and a.get("type") == "application/ld+json"

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_ld = False

    def handle_data(self, data: str) -> None:
        if self._in_ld:
            self.json_ld.append(data)


def site_pages(root: Path) -> list[Path]:
    """The built site's HTML pages, sorted, without the Search Console token."""
    return sorted(p for p in root.rglob("*.html") if p.name not in SKIP_PAGES)


def parse(path: Path, parsed: dict[Path, Page]) -> Page:
    """The parsed page at path, parsed once and kept in parsed."""
    if path not in parsed:
        parsed[path] = Page()
        parsed[path].feed(path.read_text(encoding="utf-8"))
    return parsed[path]


def markdown_text(md: Path) -> str:
    """A Markdown file's text without its fenced code blocks."""
    return re.sub(r"^```.*?^```", "", md.read_text(encoding="utf-8"), flags=re.M | re.S)


def target_file(root: Path, url: str) -> Path:
    """Built file a site URL path points at."""
    rel = unquote(urlsplit(url).path)[len(urlsplit(SITE).path) :]
    path = root / rel
    return path / "index.html" if rel == "" or rel.endswith("/") else path


def github_anchors(md: Path) -> set[str]:
    """Heading anchors GitHub generates for a Markdown file (first occurrence of each)."""
    anchors = set()
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", markdown_text(md), flags=re.M):
        heading = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", heading)
        anchors.add(re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-"))
    return anchors


def check_markdown(md: Path, root: Path, parsed: dict[Path, Page]) -> tuple[int, list[str]]:
    """Check a Markdown file's links: repo paths, heading anchors, and links into the site."""
    text = markdown_text(md)
    links = re.findall(r"\]\(([^)\s]+)\)", text)
    links += re.findall(r'(?:href|src|srcset)="([^"]+)"', text)
    failures: list[str] = []
    checked = 0
    for link in links:
        path, _, frag = link.partition("#")
        if link.startswith(SITE):
            checked += 1
            file = target_file(root, link)
            if not file.is_file():
                failures.append(f"{md.name}: {link} -> missing {file.relative_to(root)}")
            elif frag and frag not in parse(file, parsed).ids:
                failures.append(f"{md.name}: {link} -> no id {frag!r}")
            continue
        if urlsplit(link).scheme:
            continue  # external
        checked += 1
        target = (md.parent / unquote(path)).resolve() if path else md
        if not target.exists():
            failures.append(f"{md.name}: {link} -> missing {target}")
        elif frag and target.suffix == ".md" and frag not in github_anchors(target):
            failures.append(f"{md.name}: {link} -> no heading anchor {frag!r}")
    return checked, failures


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("site", type=Path, help="built site directory")
    ap.add_argument("--vnu", default=os.environ.get("VNU"), help="vnu binary or vnu.jar")
    ap.add_argument(
        "--readme", type=Path, action="append", default=[], help="Markdown file to link-check"
    )
    args = ap.parse_args()
    root: Path = args.site.resolve()
    failures: list[str] = []

    pages = site_pages(root)
    parsed: dict[Path, Page] = {}
    for path in pages:
        parse(path, parsed)

    # JSON-LD
    for path, page in parsed.items():
        for i, block in enumerate(page.json_ld):
            try:
                data = json.loads(block)
            except json.JSONDecodeError as err:
                failures.append(f"{path.relative_to(root)}: JSON-LD block {i + 1}: {err}")
            else:
                print(f"JSON-LD ok: {path.relative_to(root)} block {i + 1} ({data.get('@type')})")

    # Internal links
    checked = 0
    for path, page in list(parsed.items()):
        page_url = SITE + str(path.relative_to(root)).removesuffix("index.html")
        for link in page.links:
            url = urljoin(page_url, link)
            if not url.startswith(SITE):
                continue
            checked += 1
            file = target_file(root, url)
            if not file.is_file():
                failures.append(
                    f"{path.relative_to(root)}: {link} -> missing {file.relative_to(root)}"
                )
                continue
            frag = urlsplit(url).fragment
            if frag and file.suffix == ".html" and frag not in parse(file, parsed).ids:
                failures.append(f"{path.relative_to(root)}: {link} -> no id {frag!r}")
    print(f"Internal links checked: {checked}")

    for md in args.readme:
        n, md_failures = check_markdown(md.resolve(), root, parsed)
        failures += md_failures
        print(f"{md}: {n} links checked")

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
        sheets = sorted(root.rglob("*.css"))
        cmd += ["--errors-only", "--also-check-css", *map(str, pages + sheets)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        out = (result.stdout + result.stderr).strip()
        if result.returncode != 0:
            failures.append(f"vnu:\n{out}")
        else:
            print(f"vnu: no errors in {len(pages)} pages and {len(sheets)} stylesheets")

    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
