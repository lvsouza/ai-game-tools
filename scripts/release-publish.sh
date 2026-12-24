#!/usr/bin/env bash
#
# release-publish.sh - publish the container image for a release.
#
# Called by @semantic-release/exec after the release artifacts were validated.
#
set -euo pipefail

VERSION="${1:?usage: release-publish.sh <version>}"
IMAGE="${IMAGE:-ghcr.io/lvsouza/ai-game-tools}"
image="${IMAGE,,}"
source_ref="${image}:${VERSION}"

publish_tag() {
  local tag="$1"
  docker tag "$source_ref" "${image}:${tag}"
  docker push "${image}:${tag}"
}

if ! docker image inspect "$source_ref" >/dev/null 2>&1; then
  echo "error: image not found: $source_ref (run release-prepare.sh first)" >&2
  exit 1
fi

echo "==> publishing ${source_ref}"
publish_tag "$VERSION"
publish_tag "latest"

if [[ "$VERSION" =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)-([0-9A-Za-z-]+) ]]; then
  publish_tag "${BASH_REMATCH[4]}"
else
  IFS=. read -r major minor _patch <<< "$VERSION"
  publish_tag "${major}.${minor}"
  publish_tag "$major"
fi

if [ -n "${GITHUB_SHA:-}" ]; then
  publish_tag "${GITHUB_SHA:0:12}"
fi
