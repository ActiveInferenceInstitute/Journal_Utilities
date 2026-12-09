# Release-hosted generated corpora

Generated data that is large and reproducible is not committed. It is published as
one deterministic tarball per GitHub release, described by two tracked TSV manifests.
This is the pattern from `data/export/<format>/` (issue 005) generalized to
`data/output/` (issue 006, option B) and to ActiveInferenceJournal raw layers
(issue 009).

History is never rewritten: moving a file out of git is `git rm --cached` plus an
ignore rule, and the release is a new immutable snapshot.

## Why a bundle

A release holds at most 1,000 **assets**; a full-detail corpus or the Journal's
caption layer would not fit as one asset per file. A single tarball per batch (or per
layer, split into ≤1,000-member parts) keeps the asset count small and makes the whole
batch one verified download. Bundles are deterministic — sorted members, mode 0644,
uid/gid 0, mtime 0, gzip mtime 0 — so rebuilding the same corpus produces the same
SHA-256.

## Tags and tracked files

| Corpus | Tag | Tracked manifests |
| --- | --- | --- |
| Full-detail transcript JSONs | `corpus-full-json-<date>` | `data/output/release-manifest-<date>.tsv`, `data/output/release-inventory-<date>.tsv` |
| Journal raw layers | `raw-layers-<n>` | `data/raw-layers-<n>.tsv` (layer manifest), `data/release-manifest-raw-layers-<n>.tsv` (bundle digests) |

`<date>` is `YYYY-MM` or `YYYY-MM-DD`. The tag is `corpus-full-json-` + that suffix,
so the manifest filename determines the release.

## Manifest format

All manifests are UTF-8 TSV with an LF line ending. Paths are relative to the
repository root; tabs and newlines in a path are rejected.

### Release manifest (`release-manifest-*.tsv`)

One row per release asset (bundle):

```text
asset	bytes	sha256	path
corpus-full-json-2026-12.tar.gz	152623543	bccde9d9...	data/output
```

- `asset` — the uploaded file name;
- `bytes`, `sha256` — size and digest of the **downloaded asset**;
- `path` — repository directory the bundle unpacks into (`data/output`, or `.` for
  the Journal root).

### Inventory (`release-inventory-*.tsv`)

One row per member file:

```text
asset	bytes	sha256	path
corpus-full-json-2026-12.tar.gz	1169228	e6d73e85...	data/output/-7YZ8olj7Wo.json
```

- `asset` — the bundle that carries the member;
- `bytes`, `sha256` — size and digest of the **member**;
- `path` — destination in the repository.

The member name inside the bundle is `path` relative to the release manifest's
`path` (for example `-7YZ8olj7Wo.json`). Per-asset member counts stay ≤1,000 even
though GitHub only caps assets.

### Layer manifest (Journal raw layers)

The Journal's tracked `data/raw-layers-<n>.tsv` adds a leading `layer` column and is
both the inventory and the layer → asset mapping:

```text
layer	asset	bytes	sha256	path
transcripts	raw-layers-1-transcripts.tar.gz	...	...	data/video/.../transcript.json
captions	raw-layers-1-captions.tar.gz	...	...	data/video/.../captions/en.srt
assets-csv	raw-layers-1-assets-csv.tar.gz	...	...	data/video/.../assets/csv/tokens.csv
```

Layers are `transcripts` (`**/transcript.json` over 1 MiB), `captions`
(`**/captions/**/*.srt`), and `assets-csv` (`**/assets/csv/**/*.csv`). Small
`transcript.json` files stay tracked.

## Publishing a corpus batch (Journal-Utilities)

1. Let the pipelines write new full-detail JSONs under `data/output/` (they are
   gitignored).
2. Stage a release:

   ```bash
   python scripts/stage_corpus_release.py --date 2026-12-15
   ```

   This selects full-detail JSONs that are new or whose digest differs from every existing inventory, writes
   `release-manifest-2026-12-15.tsv` and `release-inventory-2026-12-15.tsv`, and
   builds a deterministic bundle under `data/output/release-staging/`. Use
   `--scope all` to rebuild a full snapshot and `--dry-run` to inspect the selection.
3. Commit only the two TSVs (plus the code that produced the data) in a PR.
4. Add a row to `agents/release-requests.tsv`:

   ```text
   PUBLIC/Journal_Utilities	corpus-full-json-2026-12-15	<worktree>	data/output/release-manifest-2026-12-15.tsv	Full-detail transcript JSON corpus (2026-12-15 batch)
   ```

5. The supervisor uploads the bundle, the two TSVs, and a `SHA256SUMS`, creates the
   release with `--latest=false` (a dated snapshot is not “latest”), downloads it
   again, and compares every digest. Only then does the PR land.

### Publishing Journal raw layers

```bash
python scripts/journal_raw_layers.py plan \
  --journal ../ActiveInferenceJournal --tag raw-layers-1 --apply
```

This writes `data/raw-layers-1.tsv` and `data/release-manifest-raw-layers-1.tsv` in
the Journal checkout and stages per-layer bundles under
`../ActiveInferenceJournal/.release-staging/raw-layers-1/`. The Journal then:

1. adds `.release-staging/` to its `.gitignore`;
2. commits the two manifests;
3. `git rm --cached` the listed files (no history rewrite);
4. uploads the bundles to its own `raw-layers-1` release (not latest) and verifies
   every member digest.

Do not delete a listed Journal file that has not been fetched: validation is the
guard.

## Consumer commands

### Journal-Utilities corpus

```bash
scripts/fetch_release_assets.sh corpus             # every bundle/manifest
scripts/fetch_release_assets.sh corpus 2024        # only paths matching a grep -E pattern
```

The script reads every `data/output/release-manifest-*.tsv`, downloads the bundle
from `corpus-full-json-<date>`, checks the bundle digest, extracts only after each
member digest matches, and skips files already present. Direct CLI equivalent:

```bash
python scripts/release_assets.py fetch \
  --root . \
  --manifest data/output/release-manifest-2026-12.tsv \
  --inventory data/output/release-inventory-2026-12.tsv \
  --tag corpus-full-json-2026-12 \
  --release-base https://github.com/ActiveInferenceInstitute/Journal_Utilities/releases/download
```

### ActiveInferenceJournal (008-010)

Run from a Journal-Utilities checkout with the Journal as `--root`. `fetch` accepts
the layer manifest as its inventory, so no Journal-side fetch script is required:

```bash
python scripts/release_assets.py fetch \
  --root ../ActiveInferenceJournal \
  --manifest ../ActiveInferenceJournal/data/release-manifest-raw-layers-1.tsv \
  --inventory ../ActiveInferenceJournal/data/raw-layers-1.tsv \
  --tag raw-layers-1 \
  --release-base https://github.com/ActiveInferenceInstitute/ActiveInferenceJournal/releases/download
```

`./run.sh full` should fetch first (or accept an already-fetched checkout) and then
validate; when a listed file is absent, fail with that command instead of a
traceback. Validate without downloading:

```bash
python scripts/journal_raw_layers.py validate \
  --journal ../ActiveInferenceJournal --tag raw-layers-1
```

The validator reports per layer, lists missing/mismatched paths, and prints the fetch
command. It exits 1 on any missing or digest-mismatched file.

The commit that lands this contract is recorded in
`_requests/Journal_Utilities--from-ActiveInferenceJournal--raw-layers-on-release.md`
so ActiveInferenceJournal/009 can bump its pin.

## Failure behavior

- A missing bundle or member is an error; nothing is silently skipped.
- A digest mismatch deletes the partial download and stops before replacing a file.
- `.part` files are never counted as restored.
- Corpus readers that need a release-listed file (for example
  `scripts/repair_split_transcripts.py`) print the missing paths and
  `scripts/fetch_release_assets.sh corpus`, then exit nonzero.

## Tests

- `tests/journal_utilities/test_release_assets.py` — deterministic bundle,
  round-trip extraction, missing/mismatch reports, local fetch.
- `tests/scripts/test_stage_corpus_release.py` — selection, manifest shape, 1,000-member
  split, dry run.
- `tests/scripts/test_journal_raw_layers.py` — layer mapping, present/absent/mismatch.
- `tests/test_repo_hygiene.py` — no full-detail JSON tracked; manifests well formed.
- `tests/test_coverage_floor.py` — keeps the `test-full` coverage floor from being
  removed (issue 004).
