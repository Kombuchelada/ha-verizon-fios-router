#!/usr/bin/env python3
"""release_notes.py — check a release's version and print its GitHub release notes.

The version is manifest.json's. With --tag, fails unless the tag is v<version>.
Fails unless CHANGELOG.md has a "## [<version>]" section with notes in it, so the
release workflow stops before building anything. Prints that section, install
steps and the SHA-256 of each asset given.

Usage:  release_notes.py [--tag v<version>] [asset …]

Standard library only: the release workflow runs it before installing anything.
"""

import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
from typing import NoReturn

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "custom_components" / "fios_router" / "manifest.json"
CHANGELOG = ROOT / "CHANGELOG.md"


def fail(title: str, message: str) -> NoReturn:
    # In a workflow run, an annotation that shows on the run's summary page.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::error title={title}::{message}", file=sys.stderr)
    else:
        print(f"{title}: {message}", file=sys.stderr)
    sys.exit(1)


def changelog_section(text: str, version: str) -> str:
    """The lines after "## [<version>]" up to the next heading of that level or the link
    references at the bottom, without surrounding blank lines."""
    heading = re.compile(rf"^## \[{re.escape(version)}\](\s|$)")
    lines: list[str] | None = None
    for line in text.splitlines():
        if lines is None:
            if heading.match(line):
                lines = []
        elif line.startswith("## ") or re.match(r"^\[[^\]]+\]: ", line):
            break
        else:
            lines.append(line)
    return "\n".join(lines or []).strip("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", help="the pushed tag, which must be v + manifest.json's version")
    parser.add_argument("assets", nargs="*", type=pathlib.Path, help="files to list with SHA-256")
    args = parser.parse_args()

    version = json.loads(MANIFEST.read_text())["version"]
    if args.tag is not None and args.tag != f"v{version}":
        fail(
            "Tag doesn't match the version",
            f"Pushed tag {args.tag}, but manifest.json's version is {version}, so the tag must be v{version}",
        )

    section = changelog_section(CHANGELOG.read_text(), version)
    # Sub-headings alone ("### Added" with nothing under it) aren't notes.
    if not any(line.strip() and not line.startswith("#") for line in section.splitlines()):
        fail(
            "No changelog section",
            f'CHANGELOG.md has no "## [{version}]" section with notes',
        )

    for asset in args.assets:
        if not asset.is_file():
            fail("Missing asset", f"No asset at {asset}")

    # GitHub shows every newline in release notes as a line break, so paragraphs stay on one line.
    print(section)
    print(f"""
## Install

With HACS, open **Verizon Fios Router**, download {version} and restart Home Assistant. To install by hand, unzip **fios_router.zip** into `<config>/custom_components/fios_router/` and restart Home Assistant.""")

    if args.assets:
        print("\n## SHA-256\n")
        for asset in args.assets:
            digest = hashlib.sha256(asset.read_bytes()).hexdigest()
            print(f"- `{asset.name}`: `{digest}`")


if __name__ == "__main__":
    main()
