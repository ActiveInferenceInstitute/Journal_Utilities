"""Offline end-to-end checks for the Bash batch driver."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/live_batch.sh"


def run_batch(
    tmp_path, ids, *, dry=False, budget=10000, max_videos=150, use_cli=False, fail_at="", reason=""
):
    queue = tmp_path / "queue.json"
    queue.write_text(json.dumps([{"id": vid} for vid in ids]))
    log = tmp_path / "batch.log"
    log.write_text("--- VIDEO old attempt 1 ---\nRESULT OK VERIFIED old\nFATAL_AUTH_ERROR old\n")
    progress = tmp_path / "progress.json"
    if use_cli:
        # Run a copy so the CLI's repository-relative backups stay in tmp_path.
        (tmp_path / "scripts").mkdir()
        shutil.copyfile(
            SCRIPT.with_name("sync_youtube_metadata.py"),
            tmp_path / "scripts/sync_youtube_metadata.py",
        )
        shutil.copyfile(
            Path(__file__).with_name("_offline_metadata_runner.py"), tmp_path / "runner.py"
        )
        (tmp_path / "INDEX.json").write_text('{"items":[]}')
    else:
        (tmp_path / "runner.py").write_text(
            """import argparse
parser = argparse.ArgumentParser()
parser.add_argument('--video-id', required=True)
parser.add_argument('--settle', type=int, required=True)
parser.add_argument('--quota-budget', type=int, required=True)
args = parser.parse_args()
assert args.settle == 17
assert args.quota_budget == 53
vid = args.video_id
if vid in ('good', 'bad_exit'):
    print(f'INFO: Verification PASSED for {vid}')
elif vid == 'other':
    print('INFO: Verification PASSED for wrong_video')
elif vid == 'inconclusive':
    print('WARNING: Verification check inconclusive')
print('INFO: Completed: 1 live update(s)')
raise SystemExit(int(vid in ('failed', 'bad_exit', 'inconclusive')))
"""
        )
    runner = f"{Path(sys.executable).name} runner.py"
    if use_cli:
        runner += " --apply --verify --journal ."
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=tmp_path,
        env={
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
            "PYTHONPATH": str(SCRIPT.parents[1] / "src") + os.pathsep + os.getenv("PYTHONPATH", ""),
            "PYTHONDONTWRITEBYTECODE": "1",
            "QUEUE": str(queue),
            "LOG": str(log),
            "PROG": str(progress),
            "RUNNER": runner,
            "MAX_VIDEOS": str(max_videos),
            "QUOTA_BUDGET": str(budget),
            "FAIL_AT": fail_at,
            "REASON": reason,
            "DRY_RUN": "1" if dry else "",
            "SETTLE": "0" if use_cli else "17",
        },
        capture_output=True,
        text=True,
        timeout=15,
    )
    return result, json.loads(progress.read_text()) if progress.exists() else None, log.read_text()


def test_completed_or_nonzero_cannot_mask_a_failure(tmp_path):
    result, progress, log = run_batch(
        tmp_path, ["failed", "bad_exit", "summary_only", "other", "inconclusive", "good"]
    )
    assert result.returncode == 1
    assert progress == {
        "attempted": 6,
        "succeeded": 1,
        "verified": 1,
        "failed": 5,
        "fatal_stop": False,
        "done": True,
    }
    assert log.count("RESULT FAIL") == 5
    assert "RESULT OK VERIFIED good" in log
    assert "OK INCONCLUSIVE" not in log


@pytest.mark.parametrize(
    "fail_at,reason,marker",
    [
        ("channel", "refresh", "FATAL_AUTH_ERROR"),
        ("channel", "grant", "FATAL_AUTH_ERROR"),
        ("channel", "quotaExceeded", "FATAL_QUOTA_EXCEEDED"),
        ("read", "authError", "FATAL_AUTH_ERROR"),
        ("read", "rateLimitExceeded", "FATAL_QUOTA_EXCEEDED"),
        ("update", "quotaExceeded", "FATAL_QUOTA_EXCEEDED"),
        ("update", "forbidden", "FATAL_AUTH_ERROR"),
        ("verify", "dailyLimitExceeded", "FATAL_QUOTA_EXCEEDED"),
    ],
)
def test_sanitized_client_failures_stop_the_queue(tmp_path, fail_at, reason, marker):
    result, progress, log = run_batch(
        tmp_path, ["first", "second"], use_cli=True, fail_at=fail_at, reason=reason
    )
    assert result.returncode == 1
    assert progress["attempted"] == progress["failed"] == 1
    assert progress["succeeded"] == progress["verified"] == 0
    assert progress["fatal_stop"] is True
    assert f"{marker} first" in log
    assert "private-provider" not in log + result.stdout + result.stderr
    assert (tmp_path / "calls").read_text().splitlines()[-1] == fail_at


def test_transient_read_failure_allows_next_verified_video(tmp_path):
    result, progress, log = run_batch(
        tmp_path, ["first", "second"], use_cli=True, fail_at="read", reason="backendError"
    )
    assert result.returncode == 1
    assert progress["verified"] == progress["failed"] == 1
    assert progress["fatal_stop"] is False
    assert "RESULT OK VERIFIED second" in log and "private-provider" not in log


def test_failed_runner_does_not_replenish_the_allocation(tmp_path):
    result, progress, log = run_batch(tmp_path, ["failed", "good"], budget=53)
    assert result.returncode == 1
    assert progress["attempted"] == progress["failed"] == 1
    assert progress["fatal_stop"] is True
    assert "FATAL_QUOTA_EXCEEDED good" in log


@pytest.mark.parametrize("budget", ["-1", "5+3", "n/a"])
def test_invalid_budget_is_refused_before_launch(tmp_path, budget):
    result, progress, log = run_batch(tmp_path, ["good"], budget=budget)
    assert result.returncode != 0
    assert "invalid QUOTA_BUDGET" in result.stderr
    assert progress is None and "Completed:" not in log


@pytest.mark.parametrize("limit", ["-1", "0", "1+1", "1.5", "9" * 19])
def test_invalid_video_limit_is_refused_before_launch(tmp_path, limit):
    result, progress, log = run_batch(tmp_path, ["good", "good"], max_videos=limit)
    assert result.returncode != 0
    assert "invalid MAX_VIDEOS" in result.stderr
    assert progress is None and "batch run start" not in log


@pytest.mark.parametrize("limit", [1, "001"])
def test_video_limit_restricts_the_queue(tmp_path, limit):
    result, progress, log = run_batch(tmp_path, ["good", "failed"], max_videos=limit)
    assert result.returncode == 0, result.stderr
    assert progress["attempted"] == progress["verified"] == 1
    assert "VIDEO failed" not in log


@pytest.mark.parametrize(
    "budget,completed,tail",
    [
        (0, 0, []),
        (52, 0, ["channel", "read"]),
        (53, 1, []),
        (105, 1, ["channel", "read"]),
        (106, 2, []),
    ],
)
def test_batch_budget_includes_channel_and_reserves_verification(tmp_path, budget, completed, tail):
    result, progress, log = run_batch(tmp_path, ["first", "second"], use_cli=True, budget=budget)
    calls = tmp_path / "calls"
    observed = calls.read_text().splitlines() if calls.exists() else []
    assert observed == ["channel", "read", "update", "verify"] * completed + tail
    assert progress["verified"] == progress["succeeded"] == completed
    assert progress["fatal_stop"] is (completed < 2)
    assert result.returncode == int(completed < 2)
    assert len(list((tmp_path / "data/output/yt_backup").glob("*/*.json"))) == completed
    if completed < 2:
        assert "FATAL_QUOTA_EXCEEDED" in log


def test_verified_batch_succeeds(tmp_path):
    result, progress, _ = run_batch(tmp_path, ["good"])
    assert result.returncode == 0, result.stderr
    assert progress["attempted"] == progress["verified"] == progress["succeeded"] == 1
    assert progress["failed"] == 0
    assert progress["fatal_stop"] is False


def test_dry_run_is_never_reported_as_verified(tmp_path):
    result, progress, log = run_batch(tmp_path, ["invalid_grant"], dry=True)
    assert result.returncode == 0, result.stderr
    assert "RESULT DRYRUN OK invalid_grant" in log
    assert "Completed:" not in log
    assert progress["dry_run"] == progress["attempted"] == 1
    assert progress["verified"] == progress["succeeded"] == progress["failed"] == 0


@pytest.mark.parametrize("invalid", ["", "good\nother"])
def test_invalid_queue_never_starts_a_runner(tmp_path, invalid):
    result, progress, log = run_batch(tmp_path, ["good", invalid])
    assert result.returncode != 0
    assert "QUEUE ERROR" in result.stderr
    assert progress is None
    assert "Completed:" not in log
