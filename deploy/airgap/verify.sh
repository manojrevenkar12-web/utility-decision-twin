#!/usr/bin/env sh
# Run on the site before installing: every file in the bundle must match MANIFEST.sha256.
set -eu
cd "$(dirname "$0")"
sha256sum --check --strict --quiet MANIFEST.sha256
echo "bundle verified: $(wc -l < MANIFEST.sha256) files"
