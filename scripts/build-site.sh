#!/usr/bin/env bash
# Builds docs/ the way GitHub Pages' legacy build does (the github-pages gem, in the image
# GitHub's own Pages action uses), so the result can be checked and previewed before merge.
#   scripts/build-site.sh OUT_DIR
# Needs Docker. Set PAGES_IMAGE to use another build image.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:?usage: scripts/build-site.sh OUT_DIR}"
image="${PAGES_IMAGE:-ghcr.io/actions/jekyll-build-pages:v1.0.13}"

mkdir -p "$out"
out="$(cd "$out" && pwd)"

# The image's entrypoint passes an empty GitHub token, which the github-metadata plugin
# rejects; calling the gem directly lets it read public repo data without one.
docker run --rm -u "$(id -u):$(id -g)" \
  -v "$root/docs:/site/src:ro" -v "$out:/site/out" \
  -e JEKYLL_ENV=production -e PAGES_REPO_NWO=Kombuchelada/ha-verizon-fios-router \
  -w /usr/local/bundle --entrypoint /usr/local/bundle/bin/github-pages \
  "$image" build --source /site/src --destination /site/out
