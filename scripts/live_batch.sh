#!/bin/bash
# Live YouTube metadata batch update: sequential, quota-aware, with post-settle verify.
# Bash 3.2-safe (macOS default): no mapfile, no associative arrays.
#
# All paths are repo-relative. The runner is sync_youtube_metadata.py, which is
# dry-run by default and enforces Rule 1 (no write without a Data API-fetched
# snippet + pre-update backup + quota accounting).
#
# Env/flags:
#   QUEUE        path to queue JSON (default: data/input/youtube_update_queue.json)
#   RUNNER       command prefix invoking sync_youtube_metadata.py (word-split;
#                default passes --apply and --verify). Receives --video-id,
#                --settle and --quota-budget. Exit 3 stops for quota, 4 for auth.
#   MAX_VIDEOS   positive integer limit per run (default 150, up to 7,950 units)
#   QUOTA_BUDGET units the entire run may spend, including channel checks
#   SETTLE       seconds to wait after each update before --verify re-fetch
#                (YouTube propagation delay; default 18, 0 disables)
#   DRY_RUN      if non-empty, skip all API calls (syntax/arg smoke mode)
set -eu

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QUEUE="${QUEUE:-$REPO_ROOT/data/input/youtube_update_queue.json}"
LOG="${LOG:-/tmp/live_batch_run.log}"
PROG="${PROG:-/tmp/live_progress.json}"
MAX_VIDEOS="${MAX_VIDEOS:-150}"
QUOTA_BUDGET="${QUOTA_BUDGET:-10000}"
SETTLE="${SETTLE:-18}"
DRY_RUN="${DRY_RUN:-}"
if [ -n "${RUNNER:-}" ]; then
  read -r -a runner <<< "$RUNNER"
else
  runner=(uv run --project "$REPO_ROOT" python "$REPO_ROOT/scripts/sync_youtube_metadata.py"
          --apply --verify)
fi

# Keep IDs in this shell so per-run counters survive the loop on Bash 3.2.
IDS=$(python3 - "$QUEUE" "$MAX_VIDEOS" "$QUOTA_BUDGET" <<'PY'
import json, re, sys
try:
    # Validate before slicing: a negative limit would select all but the tail.
    if not re.fullmatch(r'[0-9]{1,18}', sys.argv[2]) or int(sys.argv[2]) < 1:
        raise ValueError("invalid MAX_VIDEOS")
    if not re.fullmatch(r'0|[1-9][0-9]{0,17}', sys.argv[3]):
        raise ValueError("invalid QUOTA_BUDGET")
    with open(sys.argv[1]) as queue:
        entries = json.load(queue)
    ids = [entry['id'] for entry in entries[:int(sys.argv[2])]]
    # An empty --video-id would select the whole channel in the sync CLI.
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+', vid) for vid in ids):
        raise ValueError("invalid video ID")
    print('\n'.join(ids))
except (OSError, ValueError, KeyError, TypeError) as exc:
    sys.exit(f'QUEUE ERROR: {exc}')
PY
)
if [ -z "$IDS" ]; then
  echo "FATAL: no IDs loaded from $QUEUE" >&2
  exit 1
fi

attempted=0; verified=0; failed=0; dry=0; fatal_stop=0
remaining=$QUOTA_BUDGET
# The append-only log can include older runs. Report this invocation's counters.
write_progress() {
  python3 - "$PROG" "$attempted" "$verified" "$failed" "$dry" "$fatal_stop" "$1" <<'PY'
import json, sys
attempted, verified, failed, dry, fatal, done = map(int, sys.argv[2:])
progress = dict(attempted=attempted, succeeded=verified, verified=verified,
                failed=failed, fatal_stop=bool(fatal), done=bool(done))
if dry:
    progress['dry_run'] = dry
with open(sys.argv[1], 'w') as stream:
    json.dump(progress, stream)
if done:
    print(attempted, verified, verified, failed)
PY
}

echo "=== batch run start $(date -u +%FT%TZ) queue=$QUEUE max=$MAX_VIDEOS settle=${SETTLE}s dry_run=${DRY_RUN:+yes} ===" >> "$LOG"
while IFS= read -r vid; do
  if [ -z "$DRY_RUN" ] && [ "$remaining" -lt 2 ]; then
    # Even a no-op requires channels.list and videos.list.
    echo "FATAL_QUOTA_EXCEEDED $vid" >> "$LOG"
    fatal_stop=1
    break
  fi
  attempted=$((attempted+1))
  echo "--- VIDEO $vid attempt $attempted ---" >> "$LOG"

  if [ -n "$DRY_RUN" ]; then
    echo "RESULT DRYRUN OK $vid" >> "$LOG"
    dry=$((dry+1))
    continue
  fi

  # Each process gets a disjoint allocation. Reserve its maximum even if it
  # crashes or fails before reporting usage: channel + read + write + verify.
  allocation=53
  if [ "$remaining" -lt "$allocation" ]; then allocation=$remaining; fi
  remaining=$((remaining - allocation))
  status=0
  out=$("${runner[@]}" --video-id="$vid" --settle="$SETTLE" \
        --quota-budget="$allocation" </dev/null 2>&1) || status=$?
  printf '%s\n' "$out" >> "$LOG"
  if [ "$status" -eq 3 ]; then
    echo "FATAL_QUOTA_EXCEEDED $vid" >> "$LOG"
    failed=$((failed+1)); fatal_stop=1
    break
  fi
  if [ "$status" -eq 4 ]; then
    echo "FATAL_AUTH_ERROR $vid" >> "$LOG"
    failed=$((failed+1)); fatal_stop=1
    break
  fi

  # A summary is always logged, including on read, write and verification failures.
  if [ "$status" -eq 0 ] && grep -Fxq -e "INFO: Verification PASSED for $vid" \
      -e "Verification PASSED for $vid" <<< "$out"; then
    verified=$((verified+1))
    echo "RESULT OK VERIFIED $vid" >> "$LOG"
  else
    echo "RESULT FAIL $vid status=$status" >> "$LOG"
    failed=$((failed+1))
  fi

  if [ $((attempted % 25)) -eq 0 ]; then
    write_progress 0
  fi
done <<< "$IDS"

write_progress 1
echo "=== batch run end $(date -u +%FT%TZ) attempted=$attempted ok=$verified verified=$verified failed=$failed dry=$dry ===" >> "$LOG"
[ "$failed" -eq 0 ] && [ "$fatal_stop" -eq 0 ]
