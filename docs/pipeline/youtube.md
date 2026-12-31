# YouTube integration

The YouTube surface is **read-mostly with an explicitly guarded write path**.
Everything here enforces the pipeline handoff rules (see the repo root
`AGENTS.md` and `docs/pipeline/m3-ingest.md`):

- **Rule 1 — no write without a live snippet.** `scripts/sync_youtube_metadata.py`
  refuses to update a video unless the live snippet was fetched through the
  Data API **in the same run**. The yt-dlp/manifest fallbacks are read-only
  inputs; they can never feed a write (all 735 manifest descriptions are
  empty strings — a fallback write would erase abstracts and credits).
- **Backups before every write.** Pre-update state is saved to
  `data/output/yt_backup/<video_id>/<timestamp>.json`.
- **Dry-run by default.** Every YouTube command prints an old-vs-new diff;
  live writes require the explicit `--apply` flag.
- **Quota-aware.** Default 10,000 units per day. Caption lookup costs 50
  units and insertion costs 400. A video lookup costs 1 unit and a
  description update costs 50. Use `--quota-budget` for accounting. The
  metadata batch driver defaults to
  a quota-safe `MAX_VIDEOS=150`.

## OAuth ownership

Authorize writes via the Institute's designated Google account and select
the **Active Inference Institute** YouTube channel in the consent flow.
Write tools verify the selected channel with `channels.list(mine=true)`.
Provide public inventory keys through `YOUTUBE_API_KEY` and local OAuth
token paths through `YOUTUBE_TOKEN_PATH`. Keep credentials, reports, and
pre-update snapshots outside tracked files.

## Surfaces

| Surface | Purpose |
| --- | --- |
| `src/journal_utilities/youtube/client.py` | Data API client with strict reads for reviewed workflows. Public video and playlist reads can use an API key. Caption listing and all writes use OAuth. |
| `scripts/youtube_channel_audit.py` | Read-only link, language, series ordering, and Journal coverage audit. Produces a public-only ingest worklist and an optional reviewed description repair plan. |
| `scripts/sync_youtube_metadata.py` | Description/metadata sync with Rule-1 guard, backups, quota budget, `--dry-run` default. Replaces the dead `/blob/main/transcripts/` link with the resolving `tree/main/data/video/.../<item>` journal URL while preserving abstract, chapters, and tags. Idempotency guard: when the live snippet already equals the planned state it skips the 50-unit `videos.update` (1 list unit instead; regression test `test_idempotent_run_skips_write`). |
| `scripts/live_batch.sh` | Batch driver, repo-relative paths, quota-safe defaults. |
| `src/journal_utilities/ingest/` | Weekly channel enumeration / scaffold / reconciliation (M3) — read-only. The weekly workflow is **secret-free** (`yt-dlp` flat pass + delta full extractions; no key, no quota); the Data API path (~32 units/run) remains the manual alternative. |
| `scripts/upload_captions.py` | Reviewed English captions from WhisperX word timings. See [Caption preparation and uploads](youtube-captions.md). |

### Batch verification

`scripts/live_batch.sh` runs live updates by default. Set `DRY_RUN=1` for
an offline queue check. The runner receives `--settle` from `SETTLE`
(default 18 seconds, 0 disables the delay). Direct calls to
`sync_youtube_metadata.py` default to zero delay. The wait occurs only
between a successful update and its verification read. An already
matching live snippet passes verification without a write or delay.

A live result counts as successful only when the runner exits zero and
reports verification for the requested ID. An inconclusive readback or
a failed runner makes the batch exit nonzero. The progress JSON counts
only this run, even when the log contains older runs. Dry runs have their
own `dry_run` count and no verified successes.

`MAX_VIDEOS` limits the number of queued IDs selected before the first
runner starts. Use a positive decimal integer with up to 18 digits.
An invalid limit stops the batch before any attempt.

`QUOTA_BUDGET` limits the whole batch. Each invocation receives at most
53 units from the remaining budget via `--quota-budget`. That covers one
channel check, one snippet read, a 50-unit update and one verification
read. The driver reserves the full allocation even if the runner stops
early or finds no change. With fewer than two units left it stops before
launching another process. If the remaining allocation covers the reads
but cannot cover both update and verification, the sync refuses the write.

Custom runners must honor `--quota-budget`, `--settle` and `--video-id`.
The sync CLI exits 3 for a local or provider quota limit and 4 for an
authorization failure. Either status stops the batch and sets
`fatal_stop` in progress JSON. A queued item blocked before launch does
not increment `attempted` or `failed`. An ordinary per-video failure
exits 1 and the driver continues. The client keeps provider messages
and request URLs out of these diagnostics.

## Chapter generation and validation

`chapter_generator.py` generates timestamped chapters with Ollama or
OpenRouter from time windows across the full transcript. The gate checks the
chapter count, initial timestamp, gaps, duration coverage and title quality.
The speaker-name rule flags name-shaped titles beginning with a known given
name. Titles like “Mean Field Approximation” pass this rule. Titles like
“Karl Friston” fail it. An OpenRouter reply with no choices, an invalid first
choice or no usable message text uses one generation attempt. Exhausting
the retry limit raises `ChapterError` without accepting an unvalidated
chapter list.

Creator and YouTube auto chapters live in `data/input/video_chapters.json`.
Generated entries go in `data/input/video_chapters_llm.json` with
`source`, `model`, and `generated_at` provenance. Journal session seeding
accepts YouTube entries and generated entries that pass validation against the
duration of the relevant video part.

## Channel QA and public backlog

```bash
uv run --extra youtube python scripts/youtube_channel_audit.py audit \
  --journal /path/to/ActiveInferenceJournal \
  --report /private/scratch/youtube-qa.json \
  --worklist /private/scratch/public-backlog.json \
  --fail-on-findings
```

The audit combines the uploads listing and the channel's public playlists.
The worklist contains completed public videos owned by the selected channel
and absent from the current Journal index. Public playlist titles provide
series context for scaffolding. A malformed index or failed API page aborts
collection before publishing the report or worklist. The report counts
unavailable video details without publishing their IDs. The optional
`--check-http` tests links to known Institute hosts and reports definitive
404 or 410 responses. It omits link query strings and skips redirects.

Use the worklist with the Journal's public ingest review before scaffolding.
Run this check from the Institute's local operator environment on the chosen
weekly cadence. Use `--owner` for read-only collection with a cached,
channel-bound OAuth grant. The audit needs neither media downloads nor a
write to YouTube.

## Reviewed description repairs

Add `--plan /private/scratch/youtube-plan.json --classes dead,legacy,backlink`
to the audit to prepare a JSON review. Compare each old and proposed
description and keep the printed plan digest. Unknown destination mappings
for obsolete links remain review findings.
The exact obsolete 2022 Symposium Coda link points to the Institute's
[archived 2022 proceedings](https://doi.org/10.5281/zenodo.7402485).

```bash
uv run --extra youtube python scripts/youtube_channel_audit.py apply \
  --journal /path/to/ActiveInferenceJournal \
  --plan /private/scratch/youtube-plan.json \
  --plan-sha256 <reviewed-sha256> \
  --backup-dir /private/scratch/youtube-backups \
  --limit 10
```

Apply requires the reviewed Journal index, the selected OAuth channel, and
an unchanged live snippet for each proposed write. It preserves the title,
tags, category, and metadata language. A private snapshot is written before
each update and the live result is read back. Reruns skip descriptions
already at the reviewed state. Store API snapshots locally and refresh or
purge them within 30 days: `make yt-purge` lists snapshots, audit reports and
cached view counts past the limit, and `make yt-purge APPLY=1` deletes them.
The view-count cache used by `scripts/captions_worklist.py --fetch-views` stamps
each entry and drops anything older than 30 days on every read. Run the purge
after each channel run, and at least weekly. See the
[YouTube API Developer Policies](https://developers.google.com/youtube/terms/developer-policies).

## Local checks

```bash
make yt-dryrun                          # dry-run the sync (no VIDEO = full plan)
make yt-dryrun VIDEO=<video_id>         # one video, old-vs-new diff + backup path
make yt-purge                           # list local API data older than 30 days (dry run)
make yt-purge APPLY=1                   # delete it
uv run pytest tests/youtube tests/scripts -q
```

## Dead-link description repair (closed 2026-09-25)

The 2026-09-24 channel audit found 284 videos whose descriptions embedded a
dead
`github.com/ActiveInferenceInstitute/ActiveInferenceJournal/blob/main/transcripts/<video_id>.md`
link (the transcripts moved into the journal data tree). The sync script now
rewrites those to the resolving
`tree/main/data/video/<category>/<series>/<item>` journal URL. All 284 are
live-fixed and verified (110 write-verified in the final run, 3 confirmed
no-change by the idempotency guard — one of them because its earlier write
had in fact completed server-side despite a transport hang).

Runbook for any future repair wave:

```bash
cd /path/to/Journal_Utilities && set -a && source .env && set +a \
  && export YOUTUBE_CLIENT_SECRETS=<secrets.json> \
  && export YOUTUBE_TOKEN_PATH=<token.json> \
  && uv run --extra youtube python scripts/sync_youtube_metadata.py \
       --journal <journal-checkout> --apply --quota-budget 10000 --verify
```

Before `--apply`: fetch the live manifest (`data/output/channel_videos.json`),
review the dry-run diff, and confirm the pre-update backups are appearing
under `data/output/yt_backup/`. The run skips videos whose live description
already matches the plan (`no change, skipping write`), so re-runs after an
interrupted batch are safe and cheap.
