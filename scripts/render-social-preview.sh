#!/usr/bin/env bash
# Renders scripts/social-preview.html to the site's social preview image (1280x640), used for
# og:image and as the repo's social preview, with headless Chromium or Chrome.
#   scripts/render-social-preview.sh [OUT.png]   default: docs/images/social-preview.png
# Set CHROME to pick the browser binary; otherwise the first of chromium, google-chrome or
# macOS Google Chrome that exists is used.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/docs/images/social-preview.png}"
mkdir -p "$(dirname "$out")"
out="$(cd "$(dirname "$out")" && pwd)/$(basename "$out")"

chrome="${CHROME:-}"
if [[ -z "$chrome" ]]; then
  for candidate in chromium chromium-browser google-chrome \
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
    if command -v "$candidate" >/dev/null; then
      chrome="$(command -v "$candidate")"
      break
    fi
  done
fi
if [[ -z "$chrome" || ! -x "$chrome" ]]; then
  echo "No Chromium or Chrome found; set CHROME" >&2
  exit 2
fi

profile="$(mktemp -d)"
trap 'rm -rf "$profile"' EXIT

# Chrome is noisy on stderr even when it works: keep it, and show it only on failure.
log="$profile/chrome.log"
rm -f "$out"
if ! "$chrome" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 \
    --user-data-dir="$profile" --no-first-run --allow-file-access-from-files \
    --window-size=1280,640 --screenshot="$out" "file://$root/scripts/social-preview.html" \
    2>"$log" || [[ ! -s "$out" ]]; then
  cat "$log" >&2
  echo "$chrome did not write $out" >&2
  exit 1
fi

# PNG width and height sit at bytes 16-23 of the IHDR chunk.
size="$(python3 -c 'import struct,sys; d=open(sys.argv[1],"rb").read(24); print(*struct.unpack(">II", d[16:24]))' "$out")"
if [[ "$size" != "1280 640" ]]; then
  cat "$log" >&2
  echo "Expected 1280x640, got $size" >&2
  exit 1
fi
echo "Wrote $out ($(( $(wc -c <"$out") / 1024 )) KB)"
