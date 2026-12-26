# Data Directory

Storage for input files and processed outputs.

## Structure

```
data/
├── input/         # Source data files
│   └── livestream_fulldata_table.json  # Coda API export
├── output/        # Processed transcripts
│   └── <video_id>/                     # Per-video artifacts (see below)
├── export/        # run.py export output, one folder per format (gitignored;
│                  # snapshot in GitHub releases export-<format>, see below)
└── database/      # SurrealDB RocksDB storage — created on first `make db-start`,
                   # NOT committed to git
```

## Folders

### `database/`

SurrealDB RocksDB storage (created locally on first use; not tracked by git).
Contains session metadata, transcription status, and extracted entities when the
SurrealDB-backed data/RAG pipelines are used.

**Start database:**

```bash
make db-start
```

(starts `surreal start … rocksdb://./data/database` on `127.0.0.1:8080`; pass
`DB_BIND=<host:port>` with a non-default `DB_PASS` to expose it deliberately).

### `input/`

Source data from Coda API. Fetched with:

```bash
make fetch-coda
```

### `export/`

`run.py export` writes `plaintext/`, `pdf/`, `markdown/`, `json/` and `html/` here. The
folder is gitignored; the previously tracked snapshot (688 files per format, about 240 MB)
lives in GitHub releases `export-<format>`. Each `<format>/release-manifest.tsv` (asset, bytes,
sha256, path) is tracked, and `scripts/fetch_release_assets.sh` restores the files with their
digests checked.

### `output/`

Downloaded/transcribed artifacts, one set per video id (`<video_id>` is the 11-char
YouTube id):

- `<video_id>.json`, `youtube_<video_id>.json`, `transcripts/<video_id>.json` —
  full-detail transcript JSONs (word arrays, diarization). These are **not tracked**;
  they live in GitHub releases `corpus-full-json-<date>` and are restored on demand.
- `<video_id>.simple.json` — simplified transcript JSON (without word arrays), tracked.
- `<video_id>.simple.txt` — plain-text transcript, tracked.
- `transcripts/<video_id>.txt` — plain-text transcript used by export, tracked.
- `whisperx/` — WhisperX work-dir cache (diarization, used by
  `scripts/transcribe_worklist.py`), not tracked.
- `channel_videos.json`, `download_manifest.json` and the other small state files stay
  tracked; they are not part of the corpus release.
- `../private_videos.json` — private-video registry written by the YouTube metadata
  pipeline (at `<repo>/data/private_videos.json`, honoring `PRIVATE_VIDEOS_PATH`)

(The repo also carries legacy `<id>.vtt` / `<id>.ytdl` / `.part` files from earlier
download runs; new downloads write the `.json`/`.simple.*` set above. `.vtt` stays
tracked.)

#### Full-detail corpus releases

The 2026-12-09 decision (issue 006, option B) moved the full-detail JSONs out of git
without rewriting history. The snapshot `corpus-full-json-2026-12` is one deterministic bundle; the
manifests carry the exact count, sizes, and digests. Two tracked TSVs describe it:

- `release-manifest-2026-12.tsv` — the bundle asset, its size and SHA-256, and the
  directory it unpacks into.
- `release-inventory-2026-12.tsv` — one row per member file (asset, bytes, sha256,
  path).

Restore everything (or a `grep -E` subset):

```bash
scripts/fetch_release_assets.sh corpus
scripts/fetch_release_assets.sh corpus 2024
```

The fetch script skips files already present with the right digest, verifies the
bundle digest before unpacking, and verifies every member before it replaces a file.
A clean clone can run the pipeline without the corpus: readers that need a
release-listed file fail with a message naming the fetch command.

**Publishing a new batch** (runbook: [`docs/pipeline/release-assets.md`](../docs/pipeline/release-assets.md)):

```bash
python scripts/stage_corpus_release.py --date 2026-12-15
# commit the two new data/output/release-{manifest,inventory}-<date>.tsv files,
# add a row to agents/release-requests.tsv, and let the supervisor upload/verify.
```

## Maintenance

**Backup the local database:**

```bash
cp -r data/database data/database_backup
```

**Clear outputs:**

```bash
rm -rf data/output/*
```
