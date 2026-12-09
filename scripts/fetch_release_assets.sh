#!/usr/bin/env bash
# fetch_release_assets.sh — restore the exported journal files (data/export/<format>/, gitignored)
# from their GitHub releases, one per format (tag export-<format>), checking each SHA-256 against
# data/export/<format>/release-manifest.tsv (columns: asset, bytes, sha256, path). Files already
# present with the right digest are skipped. `uv run python run.py export` regenerates them instead.
#   scripts/fetch_release_assets.sh            every format (about 240 MB)
#   scripts/fetch_release_assets.sh <pattern>  only paths matching a grep -E pattern, e.g. /pdf/
set -euo pipefail
cd "$(dirname "$0")/.."
for manifest in data/export/*/release-manifest.tsv; do
  format=$(basename "$(dirname "$manifest")")
  base=https://github.com/ActiveInferenceInstitute/Journal_Utilities/releases/download/export-$format
  tail -n +2 "$manifest" | grep -E -- "${1:-.}" | while IFS=$'\t' read -r asset bytes sha path; do
    if [ -f "$path" ] && echo "$sha  $path" | sha256sum -c --status; then continue; fi
    mkdir -p "$(dirname "$path")"
    curl -fsSL --retry 3 -o "$path.part" "$base/$asset"
    echo "$sha  $path.part" | sha256sum -c --status || { echo "checksum mismatch: $asset" >&2; rm -f "$path.part"; exit 1; }
    mv "$path.part" "$path"; echo "fetched $path ($bytes bytes)"
  done
done
