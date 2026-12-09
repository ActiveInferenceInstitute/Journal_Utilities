#!/usr/bin/env bash
# fetch_release_assets.sh — restore generated trees from their GitHub releases.
#
#   scripts/fetch_release_assets.sh                 every export format (about 240 MB)
#   scripts/fetch_release_assets.sh /pdf/           only export paths matching a grep -E pattern
#   scripts/fetch_release_assets.sh corpus          every full-detail transcript JSON bundle
#   scripts/fetch_release_assets.sh corpus 2024     only corpus paths matching a grep -E pattern
#
# The export half restores data/export/<format>/ from releases export-<format> using
# each tracked release-manifest.tsv. The corpus half reads every
# data/output/release-manifest-<date>.tsv, downloads its bundle from
# corpus-full-json-<date>, checks the bundle and every member sha256 against the matching
# release-inventory-<date>.tsv, and only then replaces a file. Files already present with
# the right digest are skipped. See docs/pipeline/release-assets.md.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${1:-}" = "corpus" ]; then
  shift
  pattern="${1:-}"
  if [ -x .venv/bin/python ]; then
    PY=.venv/bin/python
  else
    PY=python3
  fi
  export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
  found=0
  for manifest in data/output/release-manifest-*.tsv; do
    [ -e "$manifest" ] || continue
    found=1
    base=$(basename "$manifest" .tsv)
    date=${base#release-manifest-}
    tag="corpus-full-json-$date"
    inventory="data/output/release-inventory-$date.tsv"
    if [ ! -f "$inventory" ]; then
      echo "missing inventory for $manifest: $inventory" >&2
      exit 1
    fi
    if [ -n "$pattern" ]; then
      "$PY" scripts/release_assets.py fetch --root . --manifest "$manifest" \
        --inventory "$inventory" --tag "$tag" --pattern "$pattern" \
        --release-base https://github.com/ActiveInferenceInstitute/Journal_Utilities/releases/download
    else
      "$PY" scripts/release_assets.py fetch --root . --manifest "$manifest" \
        --inventory "$inventory" --tag "$tag" \
        --release-base https://github.com/ActiveInferenceInstitute/Journal_Utilities/releases/download
    fi
  done
  if [ "$found" = 0 ]; then
    echo "no data/output/release-manifest-*.tsv found" >&2
    exit 1
  fi
  exit 0
fi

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
