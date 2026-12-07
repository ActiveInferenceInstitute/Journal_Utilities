# Journal-Utilities — Backlog

**Status:** Maintained
**Owner:** Active Inference Institute / Journal-Utilities maintainers
**Last reviewed:** 2026-11-13 (source-qualified CLI/API, disposable-database and
browser acceptance; earlier dated passes below retain their historical scope).

---

## Pass 6 — pipeline and graph reliability (2026-11-13)

- [x] **J1/J3 — Serve ownership and corpus** — occupied ports are refused without
      killing their owners. The configured corpus reaches the actual web app;
      browser navigation displayed its title and transcript with external media blocked.
- [x] **J2 — Required exports** — empty outcomes and mixed-success failures return
      nonzero; required failure stops `full` and default orchestration.
- [x] **J4/J6 — Source identity and replay** — trusted source/type/name identity,
      record-ID endpoints and deterministic edges prevent cross-source merging.
      Explicit legacy migration preserves unknown-source rows and refuses conflicting
      claims; failed edges remain pending and retry preserves historical dates.
      Real in-memory SurrealDB 4.0.1 acceptance used SDK 3.0.0, including injected
      write failure and replay. No production database was accessed or migrated.
- [x] **J5/A1 — Extraction entry point** — explicit file or pending selection performs
      work, reports totals and propagates failures. Empty queues do not construct
      the provider. `make extract-entities` selects pending work under `RAG_BASE_PATH`.
- [x] **J7 — Request boundaries** — bounded body ingestion, typed chat fields,
      pre-stream errors and bounded public pagination are covered by focused tests.
- [x] **O3/O4/O5/A2 — Maintenance** — reviewed format-only commit recorded for blame;
      stale test-count prose and Black commentary removed; both Makefile formatter
      operations now include `scripts/`.

Focused Python 3.12 checks, actual database acceptance and browser navigation
passed. This is not a full-suite, coverage, hosted-CI, live-Cohere or production
migration claim. Historical M10 metadata stamping and ME2 module-path repair
were partial steps, not prior proof of complete identity or extraction behavior.
The dated measurement files remain unchanged.

Still open: hosted billing, qualified exact-pin GNN admission (no automatic pin
bump), canonical Publishing producer adoption, admitted full-gate measurements,
GPU/live-provider/YouTube-write qualification, the sibling translation migration,
and the owner-scheduled description backlog. Existing dated entries retain the
details of those external and ownership constraints.

---

## Pass 5 — Publishing contract, verified gate state (2026-11-12)

Verification pass: every claim below was re-run on this checkout, not carried over.

- [x] **Publishing contract migration landed** — `3ed5e38` (PR #51) adds
      `docs/workflows/publishing.md` + `docs/workflows/record-identity.schema.json`,
      `scripts/gate/identity.py` (+ `identity_selftest.py`), and makes the `docs` arm
      run `scripts/gate/check_docs.py`, which chains `scripts/check_docs_links.py`,
      the identity check and the per-artifact `--verify-copy` digests. `.aii/config.yaml`
      tasks and `docs/reference/JOURNAL_SCHEMA.md` (now a pointer, not a mirror) follow the same
      contract.
- [x] **E2 formatter switch is complete** — the formatting-only commit is `9cb2642`
      ("style: apply ruff format across src, tests, scripts (52 files) [E2]"); `black`
      no longer appears in `pyproject.toml`, `Makefile`, `CONTRIBUTING.md` or
      `CLAUDE.md`, and `ruff format --check src/ tests/ scripts/` reports
      "143 files already formatted".
- [x] **Local gate evidence** — `run.py gate test` → 682 passed, 15 skipped, 2 warnings;
      `run.py gate docs` → "OK: 791 tracked Markdown file(s), links and docs index
      consistent"; `aii_sidecar validate .` → OK.
- [x] **Test counts left the docs** — `tests/README.md` points at
      `docs/_generated/gate-arms.md` instead of carrying a number (pass 4's policy is
      in force).

Open after this pass:

- [ ] **Hosted jobs still cannot run** — GitHub Actions is billing-locked org-wide. Run
      `43260889356` (push of `3ed5e38`) shows both jobs failing in 2 s with "The job was
      not started because your account is locked due to a billing issue." Local
      `run.py gate` is the only evidence; unblocked by the org owner clearing the
      billing lock.
- [x] **GNN pin moved to the estate release** (2026-11-16) — `.github/gnn-pin.json`
      now pins `Generalized_Notation_Notation` at `v5.1.0`
      (`75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf`, the tag's commit), matching the
      sibling public importers; the four hand-written places that restate it
      (`.github/GNN.md`, `.github/WORKFLOWS.md`, `docs/RUN_GUIDE.md`, the `test.yml`
      comment) moved with it. `docs/_generated/gate-arms.md` still records the
      `v5.0.3` measurement until `uv run python run.py gate report` is re-run on a
      networked host (its `test-full` and `gnn` arms need the network).
- [x] **`.git-blame-ignore-revs` still holds the placeholder** (done: the file now lists `9cb2642687b5565d752762eb8e6c921b6c21608e` with its style-only review note; verified 2026-12-06) — the file says the
      formatting commit "has NOT landed yet"; it landed as `9cb2642`. Append that
      40-char SHA (confirm it is style-only first) and drop the placeholder text.
- [x] **`tests/AGENTS.md` carries a stale count** (done: no count remains in `tests/AGENTS.md`; verified 2026-12-06) — "currently ~475 passing, 3
      API-gated skips, snapshot of 2026-08-02" contradicts `tests/README.md`'s
      no-counts policy and the measured 682 passed / 15 skipped. Replace it with a
      pointer to `docs/_generated/gate-arms.md`.
- [x] **`make format` does not cover `scripts/`** (done: `make format` runs `ruff format src/ tests/ scripts/`; verified 2026-12-06) — the target runs
      `ruff format src/ tests/` while the `format` arm checks `src/ tests/ scripts/`, so
      a contributor can run `make format` and still fail the gate. Same class as MI12
      (`make lint`).
- [ ] **`docs/_generated/gate-arms.md` predates #51** — it records commit `1d8945a` and
      "790 tracked Markdown file(s)"; the tree now has 791. Regenerate with
      `uv run python run.py gate report` (it runs `test-full`, so it needs network).
- [ ] **`test-full` reaches the network** — it runs the live `yt-dlp` download tests
      (`gate_env` removes `CI` for that arm), so its wall time varies and it stays out
      of `gate all`.
- [ ] **Heavy external flows not executed** — WhisperX/GPU, live SurrealDB, live
      Cohere, YouTube writes. Verified by code reading only; run on the target hardware
      with real credentials.
- [ ] **`Translations/` → `translations/` migration (J2/M2)** — owned by the sibling
      `ActiveInferenceJournal` repo; this repo's reader-side bridge (I4) stays until
      that `git mv` + BCP-47 normalization lands.
- [ ] **84-video description backlog** — the remainder of the original M5 audit,
      owner-scheduled pending the 10× YouTube Data API quota decision.

---

## Pass 4 — one gate entry point, measured arms (2026-11-12)

- [x] **`run.py gate` is the single gate/CI entry point** — arms `lint`, `format`,
      `types`, `test`, `test-full`, `docs`, `gnn`; the argv live once in
      `gate_commands()` and both `test.yml` jobs call `run.py gate …` instead of
      restating commands. See `docs/RUN_GUIDE.md`.
- [x] **Duplicate setup removed** — the `gate` job syncs one locked environment
      (`--extra rag --extra interface --extra export --dev`, the extras the suite
      imports); the `gnn` job installs only the pinned parser via a throwaway `uv`
      environment, so it no longer repeats a project install.
- [x] **GNN heredoc became `scripts/gnn_conformance.py`** — one implementation of the
      pin check, runnable locally for the first time; it parses sketches by path
      (`parse_gnn_formal`) and validates text (`validate_gnn_syntax`).
- [x] **Coverage left pytest's `addopts`** — the default test run no longer pays for
      coverage it discards; `test-full` measures it.
- [x] **Documentation checks became an arm** — `scripts/check_docs_links.py` fails on
      broken relative links, a `docs/*.md` missing from `docs/documentation-index.md`,
      or a top-level guide missing from `docs/README.md`.
- [x] **Measured numbers moved to a generated file** — `docs/_generated/gate-arms.md`
      is written by `run.py gate report`; `tests/README.md` and the guides no longer
      carry hand-maintained counts.
- [x] **Docs refreshed** — `docs/documentation-index.md` added (template convention),
      `docs/reference/data.md` records the SurrealDB 3.x client facts (factory + awaitables,
      `rag` extra), `AGENTS.md` stops claiming `[database]` is read by code.

Open after this pass:

- [ ] **Hosted jobs cannot run** — GitHub Actions is billing-locked org-wide; the
      local `run.py gate` is the evidence. The workflow YAML is lint-clean
      (`actionlint .github/workflows/*.yml`), but no runner executed it.
- [ ] **`test-full` reaches the network** — it runs the live `yt-dlp` download tests,
      so its wall time (see `docs/_generated/gate-arms.md`) varies with the network and
      it stays out of `gate all`.

---

## Pass 3 — documentation completion (2026-11-11)

Verification-only + completeness pass. Nothing here weakens a gate or changes runtime code.

- [x] **`docs/` index complete and modular** — `docs/README.md` links every module/workflow
      guide; no single oversized document. No new docs were needed.
- [x] **Documented commands verified** — `run.py` subcommands, `Makefile` targets, the
      `journal-ui` console script, and every `scripts/*.py` referenced in `docs/`,
      `README.md` and `AGENTS.md` resolve to a real file/subcommand.
- [x] **Folder guides added** where a real folder with ≥3 tracked files lacked one:
      `.github/`, `src/journal_utilities/{ingest,site}/` (+ `AGENTS.md`),
      `src/journal_utilities/{site,interface}/static/`, and
      `tests/{site,youtube,journal_utilities/ingest,journal_utilities/rag/unit}/`.
- [x] **README** gained a short table of contents and an honest status section (offline
      vs. network/credentials/private-checkout requirements).
- [x] **AGENTS.md** cookie guidance corrected to match the repository policy
      (cookie-free by default; never commit `cookies.txt`).
- [x] **`.aii` sidecar** tasks/artifacts refreshed to real entry points; rendered sidecar
      docs hand-synced (the `aii_platform` generator is unavailable offline).

Open after this pass:

- [x] **Test suite not run in this pass** — closed in pass 5: `run.py gate test` on a
      provisioned checkout → 682 passed, 15 skipped, 2 warnings.
- **Historical entries below reference retired scripts** — the "Follow-up pass
      (2026-08-02)" section names `scripts/translate_subtitles.py`,
      `scripts/translate_openrouter.py` and `scripts/translate_tb_watchdog.sh`; these were
      later consolidated into `scripts/translate_subtitles_openrouter.py`. Kept as history,
      not current guidance. (Note, not a task.)
- **Date-snapshot test counts** — superseded by pass 4: `tests/README.md` no longer
      carries a count (it points at `docs/_generated/gate-arms.md`). `tests/AGENTS.md`
      still does; that residue is tracked in pass 5.

---

## Scoped this pass — 2026-08-02 docs mega-deep review

Severity definitions:
- **Minor** = typo, broken link, formatting, small inaccurate claim.
- **Medium** = stale section rewrite, doc restructure, added missing guide, config fix
  that makes a documented command actually work.
- **Major** = new documentation system / high-value missing docs for a public repo.

### Major

- **MA1 — Missing public-repo governance docs** — `CONTRIBUTING.md`, `SECURITY.md`,
  `CITATION.cff` do not exist for this public org repo; add concise versions grounded
  in the actual repo (dev setup, gates, cookie policy, authors from `pyproject.toml`)
  and link them from `README.md`. ✓ `docs: add CONTRIBUTING, SECURITY, CITATION for public repo`
  (commit `bf3449f`)

- **MA2 — Live test-count refresh** — `tests/README.md` ("466 passed / 3 skipped") and
  `tests/AGENTS.md` ("~466") drifted from the 2026-08-01 pass's 471; refresh from a live
  `uv run pytest tests/` run (kept a snapshot, not a hardcoded CI promise). ✓ `docs: refresh live test counts`
  (commit `a3b543a`)

### Medium

- **ME1 — `scripts/README.md` missing guides for 7 scripts** — add sections for
  `speaker_cues.py`, `apply_speaker_names.py`, `transcribe_worklist.py`,
  `transcription_status.py`, `fetch_chapters.py`, `recover_whisperx.py`,
  `refactor_journal.py` (cross-link `docs/reference/JOURNAL_SCHEMA.md`); it currently documents
  only 6 of 13 scripts. ✓ `docs(scripts): document all CLI tools` (commit `60583a4`)

- **ME2 — `make extract-entities` runs a nonexistent module** — `Makefile` target runs
  `uv run python -m journalrag.main`; no `journalrag` package exists (it is
  `journal_utilities.rag.main`). `docs/operations/rag.md` tells users to run `make extract-entities`.
  Fix the target so the documented command works. ✓ `fix(make): extract-entities -> journal_utilities.rag.main`
  (commit `06a1356`)

- **ME3 — `make db-start` hardcodes an internal machine path** — `rocksdb:///mnt/md0/projects/Journal-Utilities/data/database`
  is a private absolute path and broken on every other machine; use the repo-relative
  `rocksdb://./data/database` (matches `data/README.md`). ✓ `fix(make): portable db-start path`
  (commit `06a1356`)

- **ME4 — `.env.example` leaks internal paths and lists unused vars** — `WAV_DIRECTORY` /
  `OUTPUT_DIR` contain `/mnt/docs/…` and `/mnt/md0/…` (legacy WhisperX-only, kept with
  neutral placeholders); remove `API_KEY` (YouTube Data API v3 — module deliberately
  avoids it), `JOURNAL_REPO_DIR`, `YOUTUBE_CHANNEL_ID` (no code consumer). ✓ `chore(env): de-private .env.example`
  (commit `a24a223`)

- **ME5 — README uses static placeholder shields for tests/coverage** — replace the
  fake `tests-pytest` / `coverage-pytest` shields.io badges with the real GitHub Actions
  CI badge for the public workflow. ✓ `docs(readme): real CI badge` (commit `bf3449f`)

- **ME6 — `docs/reference/configuration.md` claims `[transcribe]`/`[database]` control behavior,
  but nothing consumes them** — `[download]`, `[export]`, `[interface]`, `[general]`,
  `[pipeline]` are read by `run.py`; `[transcribe]` and `[database]` are not read by any
  code (env vars `HF_TOKEN`/`DB_*` drive those). Document this accurately, move the
  misplaced `[pipeline]` section out of "Environment Variables", and add the missing env
  rows (`CODA_API_TOKEN`, `CHAT_MAX_*`, `PRIVATE_VIDEOS_PATH`). ✓ `docs(config): accurate section consumers + env reference`
  (commit `d7d8974`)

### Minor

- **MI1 — `docs/pipeline/youtube.md` stale enumeration method** — claims the `UU…` uploads
  playlist "contains every public video"; `channel.py` unions the `/videos` +
  `/streams` + `/shorts` tabs (the `UU…` form truncates at ~100). Also add `description`
  / `url` to the documented `VideoInfo` fields. ✓ `docs(youtube): tabs-union enumeration`
  (commit `b7255a0`)

- **MI2 — `make transcribe` described as WhisperX everywhere, but runs local
  mlx-whisper** — `Makefile` `transcribe:` runs `scripts/transcribe_missing.py`.
  Fix in `docs/pipeline/transcription.md` (GPU section), `src/journal_utilities/AGENTS.md`
  ("Legacy Operations" table), and the Makefile help text. ✓ `docs(transcribe): make transcribe is local mlx-whisper`
  (commit `60583a4`)

- **MI3 — `docs/operations/chat_engine.md` chunk-size and missing env row** — context chunks are
  `MAX_CONTEXT_CHARS // 3` ≈ 2600 chars (not "approx 2000"); add undocumented
  `CHAT_MAX_SESSIONS` (200). ✓ `docs(chat): exact chunk size + CHAT_MAX_SESSIONS`
  (commit `b7255a0`)

- **MI4 — `docs/operations/rag.md` stale model example** — `COHERE_MODEL` default is
  `command-a-03-2025` (`rag/settings.py`, `.env.example`), doc says `command-r-plus`.
  ✓ `docs(rag): current COHERE_MODEL default` (commit `b7255a0`)

- **MI5 — `CLAUDE.md` stale/incorrect rows** — `run.sh` "legacy, still functional" (file
  was removed from the repo), `API_KEY` env row (unused; module avoids the Data API),
  and `[download]` config keys missing `audio_format`, `video_quality`,
  `transcript_languages`. ✓ `docs(claude): drop removed run.sh, fix env/config tables`
  (commit `b6503dc`)

- **MI6 — test-docstring package-name drift** — `tests/journal_utilities/rag/conftest.py`
  and `tests/journal_utilities/rag/unit/test_pipeline.py` reference the old
  `journalrag` package / `tests/journalrag/` path; point at `journal_utilities` and
  `tests/journal_utilities/rag/`. ✓ `chore(tests): fix journalrag naming drift in docstrings`
  (commit `a3b543a`)

- **MI7 — `docs/reference/configuration.md` misplaced `[pipeline]` heading** — `### [pipeline]`
  sits inside "## Environment Variables"; move to the sections list. (Fold into ME6.)

- **MI8 — TODO.md historical stale backticked paths** — the historical section's
  bare test paths (tests/test_downloader.py, tests/test_audit_functions.py) →
  actual tests/journal_utilities/…. (Fixed in this rewrite; see historical
  section below.)

- **MI9 — `docs/reference/JOURNAL_SCHEMA.md` provenance table cites `assets/csv/` but the
  per-item tree omits it** — add `csv/` to the assets listing. ✓ `docs(journal-schema): assets/csv in tree`
  (commit `b7255a0`)

- **MI10 — `data/README.md` stale layout** — documents a `database/` dir that does not
  exist in the repo and `[session_name]_simplified.json` naming; actual output is
  `{video_id}.json` / `{video_id}.simple.json` / `{video_id}.simple.txt` (+
  `youtube_`-prefixed variants from the WhisperX pipeline). ✓ `docs(data): real output layout`
  (commit `d7d8974`)

- **MI11 — `.vscode/settings.json` disables pytest** — `python.testing.pytestEnabled:
  false` contradicts the repo's pytest workflow; enable pytest and drop the unittest
  config. ✓ `chore(vscode): enable pytest for the repo workflow` (commit `06a1356`)

- **MI12 — `Makefile` help + `make lint` mismatch with CI** — `make lint` checks only
  `src/ tests/` while CI checks `src/ tests/ scripts/`; align so `make lint` reproduces
  the CI gate. ✓ `fix(make): lint covers scripts/ like CI` (commit `06a1356`)

---

## Completed / Closed

### Historical — 2026-08-01 pass (deepest hostile red-team review)

Everything below was implemented and verified in the 2026-08-01 pass. Final gates:
`uv run pytest tests/` = **471 passed, 3 API-gated skips, 2 warnings (~100s)**;
`uv run ruff check src/ tests/ scripts/` = **All checks passed**;
`uv run mypy src` = **Success: no issues in 41 files**; CI golded gate
`scripts/validate_journal.py` = **All checks passed**. No further action required.

> Historical note: the earlier "Major — Scoped (deferred)" list from that pass is now fully
> resolved. All items below were previously scoped; each has since been **implemented** in
> source + tests + docs and verified green. Nothing major remains open from that pass.

#### MAJORS — implemented in the 2026-08-01 pass (M1–M11)

**M1 — yt-dlp transcript strategy dead path — `download/downloader.py` + `tests/journal_utilities/test_downloader.py`**
`_convert_vtt_to_text(best_file, final_path)` (was a one-arg `TypeError` swallowed at runtime, always
falling back to the API). Added `_pick_transcript_vtt` (manual-over-auto, deterministic) and a no-mock
regression test asserting the yt-dlp `SUCCESS` path converts a real VTT → `.txt`.

**M2 — lint/type gates green + CI enforcement — repo-wide (`src/`, `tests/`, `scripts/`, `pyproject.toml`, `.github/workflows/test.yml`)**
Auto-fixed 399 mechanical ruff issues; fixed the substantive remaining rules (F401/F841/B904/E702/N806/
E402/UP031 + script + src annotations). `make lint` (`ruff check src/ tests/`) and `ruff check scripts/`
now pass. mypy strict reduced 91→0: parametrized/typed fixes across the `data/`/`youtube/`/`rag/`/
`download/`/`export` modules, plus documented mypy config (third-party SDK
stub noise disabled; legacy untyped GPU/Cohere modules scoped via per-module ignore; bare-generic
relaxation). CI now runs `ruff check src/ tests/ scripts/` + `mypy src` in addition to the existing gate.
(A `ruff format --check` CI step was considered and dropped: the tree is black-formatted, so a ruff-format
gate would force a 50-file style-only diff against the repo's established `black` convention.)

**M3 — SurrealQL injection via f-string interpolation — `data/database.py`, `youtube/youtube.py`, `transcribe/transcribe.py`, `scripts/fix_scheduled_dates.py`**
All dynamic values parameterized through `query(sql, params)` (`WHERE import_run_id = $id`,
`UPDATE $id …`, `LIMIT $limit`, youtube metadata `UPDATE $id MERGE {…}`); invalid backslash "escaping"
removed.

**M4 — `rollback_import` cross-run delete — `data/database.py` + `tests/journal_utilities/test_audit_functions.py`**
Rollback now deletes the **exact** record id created during that run (from `import_audit.result_data`),
never re-matching by `session_name`; audit update parameterized (`$rid`/`$ts`). Test updated to the new
contract and asserts the delete/update bind params.

**M5 — transient error permanently marked a video private — `youtube/youtube.py`**
`insert_metadata_youtube_api` now only calls `mark_video_private` on definitive 403/404/
"not found"/"unauthorized"; transient failures log + skip instead of silently dropping the video forever.

**M6 — runtime state written into the source tree — `youtube/youtube.py`**
Private-video registry moved out of the package dir via `_private_videos_path()`: honors
`PRIVATE_VIDEOS_PATH`, otherwise resolves under `<repo>/data/`. Env-configurable and non-editable-install safe.

**M7 — library module global side effects — `transcribe/transcribe.py`**
Removed import-time `load_dotenv('../.env')` + root-`logging.basicConfig`; added
`logger = logging.getLogger(__name__)` (%-style); `.env` loaded only in `__main__`.

**M8 — rows without a YouTube URL silently dropped — `data/importer.py`**
Empty-`YouTube` rows now each write a `parse_youtube_id`/`skipped` `import_audit` record and are counted
in `stats["skipped"]` — every row is accounted for (no invisible provenance break).

**M9 — DOM / markup XSS in the SPA — `interface/static/app.js`**
`renderMarkdown()` now HTML-escapes as its first step (assistant/streamed output can no longer execute).
`video_id` sanitized through a new `safeVideoId()` (`^[A-Za-z0-9_-]{11}$`) at all four interpolation
sites (card onclick/data-id, youtube embed src, `askAboutVideo`, chat context tags). Replaced the
no-op `patch(ChatEngine)` test with a real behavioral test + a 413 oversized-message test.

**M10 — cross-transcript entity merging in the graph — `rag/adapters/entity_adapter.py` + `rag/graph/surreal_client.py`**
`convert_extracted_entities` stamps `metadata["source"]` (from `core.source`) onto every entity;
`SurrealDBClient.create_entity` scopes the merge (SELECT/create) by source when present — generic names
like "Insight 1" no longer merge across videos.

**M11 — `refactor_journal.py --apply` no-op stub — `scripts/refactor_journal.py`**
`--apply` now refuses (exit 1, clear message) pointing at the safe out-of-place `--build <dir>` +
`validate_journal.py` workflow; the misleading docstring was corrected. No more silent false-success.

#### Deferred backlog from that pass — now all implemented (previously MINOR/MEDIUM)

- `/api/videos?q=` search mode now honors `offset`/`limit` and reports the **true** result total
  (`SearchIndex.search(limit=None)`; `Interface app.py` returns real `total`).
- `fix_scheduled_dates.py`: `.env` load made CWD-independent; `UPDATE {id}` parameterized to `UPDATE $id`.
- `apply_speaker_names.py` / `patch_whisperx.py` / `recover_whisperx.py` annotations + cleanups.
- `transcriber.find_missing_transcripts`: single-pass count (minor double-iteration removed).
- `render/renderer.py`: `course.json` `last_updated` only bumps when a module was actually created
  (idempotent scaffolding).
- `transcribe/transcribe.py`: blocking WhisperX run moved onto `asyncio.to_thread`.
- RAG: `settings.py` secrets optional at import (no import crash); transcript `date` derived
  deterministically from the filename (`_date_from_filename`) instead of `datetime.now()`.

#### Earlier same-day pass — implemented (Medium/Minor)

**Download/source:** yt-dlp UA centralized on every path; `download_audio`/`download_video` no longer
report false SUCCESS on 0-byte/missing artifacts; `channel.py`/`playlist.py` UA; `playlist.py`
`TimeoutExpired` handled; `transcribe.py` `download_audio` UA + timeout.

**Interface/chat:** `/api/audio` Range handler (suffix/open-ended/bounds/416); CORS
`allow_credentials=False`; chat session bound + size caps; chat error sanitization; `data_loader` sort
whitelist + numeric coercion + tail-window + tokenizer threshold; chat model persistence.

**Export:** HTML title/URL escaping; markdown YAML frontmatter escaping.

**Data/scripts/utils:** `--transcribe-missing` import fix; coda pagination cap + retry deadline;
`naming.slugify` no longer collapses to "" (+2 tests); `patch_whisperx` `rmtree(ignore_errors=True)`;
`importer` print→logger; `database` URL credential redaction; `youtube` lazy `pyytdata` + module logger;
`categorizer` dead code removed.

**Docs/policy:** `tests/README.md` + `tests/AGENTS.md` live test counts; `interface/AGENTS.md` API table;
root `AGENTS.md` mock-policy reconciled; `docs/operations/REFACTOR_READINESS.md` marked a historical snapshot.

---

## Open / deferred (after this pass)

- **Heavy external flows not executed** — WhisperX/GPU, live SurrealDB, live
  Cohere, YouTube network downloads. Claims verified by code reading instead; run
  these only on the target hardware with real credentials. (During the follow-up
  pass a live OpenRouter subtitle-translation run was observed against the
  sibling journal — it was left untouched, and its CLI contract is unchanged.)
- **Coverage %** — intentionally not hardcoded anywhere (docs policy); see live
  `uv run pytest tests/ --cov-report=term-missing`. Confirmed no-action.

---

## Follow-up pass — deferred items landed (2026-08-02)

- **TR1 — Land the subtitle-translation feature** (was "README `docs/pipeline/translation.md`
  row" + untracked WIP): committed `scripts/translate_subtitles.py` (local Ollama),
  `scripts/translate_subtitles_openrouter.py` (hosted OpenRouter),
  `scripts/translate_tb_watchdog.sh` (portable resumable watchdog),
  `tests/journal_utilities/test_translate_subtitles{,_openrouter}.py`, the new
  `docs/pipeline/translation.md`, the README docs-table row, and the
  `.translate_tb_watchdog.lock*` gitignore pattern. The earlier duplicate OpenRouter
  variant (`scripts/translate_openrouter.py`) was **consolidated** into
  `translate_subtitles_openrouter.py` — its placeholder-hash skip, batch echo
  guard, and per-cue fallback were ported, all 34 ruff errors fixed (annotations),
  black-formatted, and the `~/.hermes/.env` API-key fallback replaced with the
  repo's gitignored `.env` (public-repo safe). No personal paths remain in any
  committed file (swept). ✓ `feat(translate): land subtitle translation pipeline (local Ollama + hosted OpenRouter)` (commit `177d2cf`)
- **TR2 — Drop the duplicate CI lint step** — the "Lint the journal integrity
  gate" step (`ruff check scripts/validate_journal.py`) was a subset of the
  repo-wide `ruff check src/ tests/ scripts/`; removed. ✓ `ci: drop duplicate lint step (covered by the repo-wide ruff check)` (commit `e0e0dd8`)
- **TR3 — Coverage policy** — confirmed: counts/coverage stay out of committed
  docs by design; nothing to implement.

---

## Round-2 agent-ergonomics pass — 2026-08-31 (lane E)

- [x] **scripts/README.md covered 6 of 24 scripts by name; 4 on-disk scripts
      entirely undocumented** (`build_pages_site.py`, `derive_captions_from_json.py`,
      `sync_youtube_metadata.py`, `txt_to_segments.py`). Added a pipeline map
      (ingest → transcribe → captions → speakers → journal v2 maintenance →
      pages/translation surfaces) at the top plus per-script sections for the four
      missing ones. Acceptance: a mechanical name-scan of `scripts/*.py` vs
      `scripts/README.md` reports zero undocumented scripts; all referenced paths
      exist on disk. ✓ this pass
- [x] **Verified Makefile target references and docs script references resolve**
      (`-m` module paths and `scripts/*.py` args in `Makefile`, plus every
      `scripts/…py` mention in `docs/*.md`). All resolve; no stale commands found
      this pass. Acceptance: zero missing refs in the same mechanical scan. ✓
- [x] **Documentation test-count snapshot drift** — superseded by pass 4: counts moved
      to the generated `docs/_generated/gate-arms.md`, so there is no hand-maintained
      snapshot to refresh. (`tests/AGENTS.md` still holds one; see pass 5.)

## E2 M0 CI-gates pass — 2026-09-23 (feat/m0-ci-gates)

- [x] **E2 remainder — formatting-only commit + black removal** — the CI surface
  `.github/workflows/test.yml` gates `ruff format --check src/ tests/ scripts/` (required
  check: `test`) and `.pre-commit-config.yaml` runs ruff (check + fix), ruff format, and
  mypy on src; this reverses the M2 decision that dropped the ruff-format gate.
  **Landed:** the formatting commit is `9cb2642` ("style: apply ruff format across src,
  tests, scripts (52 files) [E2]", merged in `1750603`); `black` is gone from
  `pyproject.toml`, `CONTRIBUTING.md`, `CLAUDE.md` and `Makefile` (the `make format`
  target was rewritten to run `ruff format` rather than removed), and
  `ruff format --check src/ tests/ scripts/` → "143 files already formatted".
  **Residue:** `.git-blame-ignore-revs` still carries the placeholder commentary — see
  pass 5. (`make format` not covering `scripts/` is also tracked in pass 5.)

## Notes for the next reviewer

- Test/corpus counts are measured, never hand-written — `uv run python run.py gate report`
  writes `docs/_generated/gate-arms.md`; run `uv run pytest tests/ -q` for a live number.
- Gate entry point: `uv run python run.py gate lint format types test docs` (plus `gnn`);
  the argv exists once in `gate_commands()` in `run.py` and both CI jobs call it. See
  `docs/RUN_GUIDE.md`.
- The journal schema is defined by ActiveInferenceJournal, not here — `docs/reference/JOURNAL_SCHEMA.md`
  links the canonical prose and describes only how this pipeline writes and checks it. The
  read-only maintenance gates are
  `scripts/{enrich_metadata,repair_split_transcripts,generate_journal_indexes,validate_journal}.py`.
- This section's 2026-08-02 pass was docs-only + config fixes; the follow-up pass landed the
  subtitle-translation feature (local Ollama + hosted OpenRouter engines, see
  `docs/pipeline/translation.md`).

---

## I4 — site-builder language coverage fix (2026-09-23, fleet agent ju-site-langs)

**Finding (verified):** `site/builder.py` read only the lowercase `translations/`
subdirectory with `tr_dir.glob("*.srt")` and used the raw penultimate dot
segment as the language key. Against the canonical journal repo (560 of 573
items keep translations in legacy capital-T `Translations/`, per the 2026-09-23
handoff), that made almost every item report `languages: []` in the site
manifest. The sibling local checkout has all 178 translation-bearing items in
lowercase `translations/`, so the before/after item count there is flat; the
spellings fix is proven by unit tests (both spellings, `.SRT` extension case,
both-spelling dedupe on case-sensitive CI).

**Fixed this pass:**
- `builder.py`: translation discovery is now case-insensitive for the directory
  (`translations/` or `Translations/`, lowercase preferred, files deduped by
  name) and the `.srt` extension; language keys strip trailing parenthetical
  annotations (`.chi(translated)` → `chi`, `.en(ca)` → `en`) and reject
  non-language segments (real junk existed: two transcript-dump SRTs in
  BookStream_001 exposed as fake "languages" like
  `08 ~  Governing Continuous Transformation_transcript`).
- `translate_subtitles_openrouter.py`: the resume guard (`existing_translation`)
  checks both `translations/` spellings, so a run never re-pays OpenRouter for
  output already produced in either spelling.
- Tests: `tests/journal_utilities/test_site_builder.py` (lang-key variants,
  capital dir, `.SRT` extension, both-spelling dedupe — skipped on
  case-insensitive filesystems, runs in CI — and manifest `languages` from a
  capital-`Translations/` tree) and
  `tests/journal_utilities/test_translate_subtitles_openrouter.py` (guard unit
  test + end-to-end `main()` skip proof with no API call).

**Real-data measurement** (local sibling checkout
`instituteos/repos/ActiveInferenceJournal`, 573 items with metadata.json):
items with ≥1 language 178 → 178 (all lowercase dirs locally); distinct lang
keys 26 → 22, dropping 2 garbage keys and un-annotating 12 `(translated)`-tag
keys. On the canonical repo the same change lifts language-bearing items from
13 to all items holding either spelling (~144+ per the handoff's
~2,880 capital-T SRTs), pending the M2 migration to a single normalized tree.

**Follow-up:** J2/M2 still owns the `Translations/` → `translations/` git mv +
BCP-47 normalization (`chi` → `zh-Hans`, `dut` → `nl`, …); this fix is the
reader-side bridge until that migration lands.

## M5 — YouTube dead-link description repair (2026-09-24, channel UCbPq2w41ZaJSWtpCq4BE6Dg)

**Problem:** 284 video descriptions on the Active Inference channel embed a dead
`github.com/ActiveInferenceInstitute/ActiveInferenceJournal/blob/main/transcripts/<id>.md`
link. The transcripts moved into the journal data tree; the blob URLs 404.

**Fix (in flight / mostly done):**
- `scripts/sync_youtube_metadata.py` replaces the dead blob link with the
  resolving `tree/main/data/video/.../<item>` journal URL (abstract, chapters,
  tags preserved; audit-fix plan in untracked `data/output/audit_fix_plan.json`).
- Rule 1 held throughout: every write preceded by a same-run Data API fetch,
  a pre-update backup (`data/output/yt_backup/<id>/<ts>.json`), and a reviewed
  284-video dry-run diff. 171/284 descriptions live and verify-PASSED on
  2026-09-24; the remaining 113 run after the PT-midnight quota reset.
- Hardening landed on `main` this session: `youtube/client.py` now bounds all
  Data API requests with a 120 s socket timeout (a dead connection had stalled
  a `videos.update` indefinitely), and the sync script skips unchanged snippets
  (idempotency guard: 1 read unit instead of a 50-unit write; regression test
  `test_idempotent_run_skips_write`).
- Docs: `docs/reference/privacy.md` added and indexed (pipeline touches only the
  Institute's own public content; writes are OAuth `youtube.force-ssl` under
  `admin@activeinference.institute`).

**CLOSED 2026-09-25 — 284/284 live-fixed.** The post-reset run (00:02 PT,
persistent service over the 113-entry evidence-built manifest) finished with
zero errors: 110 write-verified PASSED, 3 correctly skipped as no-change by
the idempotency guard (`wDYI7pOGamI` — its batch1 write had in fact completed
server-side despite the transport hang — plus `ElKVfCJrIHM`, `kXw1CPRkJCw`);
all 3 live-confirmed via API (dead link absent, `tree/main/data/video/...`
link present). Full channel manifest restored from
`data/output/channel_videos_all.json.bak` (735 videos). Quota spent well
inside the default 10k/day. The deferred 84-video backlog from the original
audit remains owner-scheduled pending the 10× quota extension decision.


## M4 — static per-item pages, sitemap.xml, robots.txt (2026-09-24, site wave)

**Implemented this cycle** (spec: ActiveInferenceJournal
`docs/m4-site-spec.md`):
- `site/pages_site.py`: one crawlable `/item/<series>/<item>/index.html` per
  INDEX item — server-rendered title/guests/date/summary, per-part
  YouTube-nocookie embeds, provenance-gated chapters as `?t=` jump links,
  full transcript text (part-tagged), VideoObject + hasPart Clip + Dataset
  JSON-LD, canonical/OG/Twitter head tags, breadcrumb + prev/next + SPA links.
- `site/sitemap.py`: urlset with root + one `<url>` per item; `<lastmod>`
  strictly from `parts[].upload_date`, omitted when unknown (never
  fabricated); no `changefreq`/`priority`. `robots.txt` references the
  sitemap.
- `site/builder.py`: `build_site(..., static_pages=True)` bakes pages +
  sitemap + robots and fails the build on any pages/sitemap ↔ processed-item
  count mismatch; per-item language lists ride the I4 case-insensitive
  translation discovery with M2 normalization (`chi` → `zh-Hans`, …).
- `scripts/build_pages_site.py`: CLI with dry-run default, `--apply`,
  `--check` drift gate.
- Tests: `tests/site/test_pages_site.py` + `test_sitemap.py` and M4 additions
  to `tests/journal_utilities/test_site_builder.py` (no-mock synthetic trees:
  per-item bundle, JSON-LD shape, sitemap entries, per-item language
  coverage).

**Evidence:** `uv run pytest tests/journal_utilities/test_site_builder.py
tests/site -q` → 23 passed, 1 skipped (case-insensitive-filesystem dedupe
skip, runs in CI). Real-tree smoke build against the journal worktree:
`uv run python scripts/build_pages_site.py --journal
<ActiveInferenceJournal worktree> --output /tmp/m4-smoke-site --apply` →
573 items, 573 item pages; sitemap.xml 574 `<loc>` (root + 573 items, 0
`<lastmod>` — this tree's `metadata.json` parts carry no `upload_date`, so
omitted per the no-fabrication rule); robots.txt matches the spec exactly;
sample page canonical, transcript paragraphs, and JSON-LD (Dataset +
VideoObject per part) verified. Manifest language coverage on this tree:
139/573 items with ≥1 translation (post-I4 dual-spelling discovery).
