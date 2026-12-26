#!/usr/bin/env python3
"""
Journal-Utilities — Top-level pipeline runner.

Reads ``config.ini`` for all pipeline settings and exposes subcommands:

    uv run python run.py config        Show current configuration
    uv run python run.py export        Export transcripts (formats from config.ini)
    uv run python run.py download      Download from YouTube (options from config.ini)
    uv run python run.py serve         Start the web interface
    uv run python run.py test          Run the test suite
    uv run python run.py full          Run the full pipeline
    uv run python run.py journal-check Validate a sibling ActiveInferenceJournal checkout
    uv run python run.py gate [ARM…]   Run gate arms (the commands CI runs)

The gate arms live in one table (`gate_commands`); CI calls this entry point
instead of restating the commands. See `docs/RUN_GUIDE.md`.
"""

from __future__ import annotations

import argparse
import configparser
import errno
import json
import logging
import os
import socket
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config.ini"

# ---------------------------------------------------------------------------
# Auto-bootstrap: re-exec via ``uv run`` when not inside the project venv.
# This lets bare ``python run.py`` work without manual ``uv run``.
# ---------------------------------------------------------------------------

_VENV_DIR = PROJECT_ROOT / ".venv"


def _in_project_venv() -> bool:
    """Return True when the running interpreter lives inside .venv/."""
    try:
        return Path(sys.executable).resolve().is_relative_to(_VENV_DIR)
    except (TypeError, ValueError):
        return False


def _bootstrap_via_uv() -> None:
    """Re-exec this script under ``uv run`` so all deps are available."""
    import shutil

    uv = shutil.which("uv")
    if uv is None:
        return  # uv not installed — fall through and hope for the best

    cmd = [uv, "run", "python", str(Path(__file__).resolve()), *sys.argv[1:]]
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    logger_boot = logging.getLogger("journal_utilities.run")
    logger_boot.info("Re-executing under uv for dependency resolution …")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    sys.exit(result.returncode)


def _gate_requested() -> bool:
    """True when this invocation selects the ``gate`` subcommand.

    The gate resolves its own interpreters and environments (and reports a
    missing dev toolchain explicitly), so it must not pay for a pipeline-env
    bootstrap first. ``uv run --no-project python run.py gate gnn`` depends on
    this: that job installs only the pinned parser.
    """
    argv = sys.argv[1:]
    for index, token in enumerate(argv):
        if token != "gate":
            continue
        previous = argv[index - 1] if index else ""
        return previous not in {"--config", "--log-level"}
    return False


# Only auto-bootstrap when run as a script, not when imported by tests
if (
    __name__ == "__main__"
    and not _in_project_venv()
    and "_UV_BOOTSTRAPPED" not in os.environ
    and not _gate_requested()
):
    os.environ["_UV_BOOTSTRAPPED"] = "1"
    _bootstrap_via_uv()

# Ensure the source package is importable when run directly
_src = str(PROJECT_ROOT / "src")
if _src not in sys.path:
    sys.path.insert(0, _src)

logger = logging.getLogger("journal_utilities.run")


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------


def load_config(path: Path = CONFIG_PATH) -> configparser.ConfigParser:
    """Load and return the INI config, falling back to defaults."""
    config = configparser.ConfigParser()
    if path.exists():
        config.read(path, encoding="utf-8")
        logger.info("Loaded config from %s", path)
    else:
        logger.warning("Config file not found: %s — using defaults", path)
    return config


def get_bool(
    config: configparser.ConfigParser, section: str, key: str, fallback: bool = False
) -> bool:
    """Read a boolean value from config with a fallback."""
    try:
        return config.getboolean(section, key, fallback=fallback)
    except (ValueError, configparser.Error):
        return fallback


def get_str(config: configparser.ConfigParser, section: str, key: str, fallback: str = "") -> str:
    """Read a string value from config with a fallback."""
    try:
        return config.get(section, key, fallback=fallback)
    except configparser.Error:
        return fallback


def get_int(config: configparser.ConfigParser, section: str, key: str, fallback: int = 0) -> int:
    """Read an integer value from config with a fallback."""
    try:
        return config.getint(section, key, fallback=fallback)
    except (ValueError, configparser.Error):
        return fallback


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------


def cmd_config(config: configparser.ConfigParser, _args: argparse.Namespace) -> int:
    """Display the current configuration."""
    print("\n╔══════════════════════════════════════════════════════════════╗")
    print("║           Journal-Utilities — Current Configuration        ║")
    print("╚══════════════════════════════════════════════════════════════╝\n")

    if not CONFIG_PATH.exists():
        print("⚠  No config.ini found — using defaults\n")
        return 0

    for section in config.sections():
        print(f"  [{section}]")
        for key, value in config.items(section):
            if not value:
                print(f"    {key} = (empty)")
            elif value.lower() in ("true", "yes", "1"):
                print(f"    {key} = {value}  ✓")
            elif value.lower() in ("false", "no", "0"):
                print(f"    {key} = {value}  ✗")
            else:
                print(f"    {key} = {value}")
        print()

    return 0


def cmd_export(config: configparser.ConfigParser, _args: argparse.Namespace) -> int:
    """Export transcripts using formats from config.ini."""
    from journal_utilities.export import ExportFormat, export_transcripts

    data_dir = get_str(config, "general", "data_dir", "data/output")
    export_dir = get_str(config, "export", "output_dir", "data/export")

    transcript_dir = PROJECT_ROOT / data_dir / "transcripts"
    output_dir = PROJECT_ROOT / export_dir

    # Build format list from config
    fmt_map = {
        "plaintext": ExportFormat.PLAINTEXT,
        "pdf": ExportFormat.PDF,
        "markdown": ExportFormat.MARKDOWN,
        "json": ExportFormat.JSON,
        "html": ExportFormat.HTML,
    }

    formats: list[ExportFormat] = []
    for name, enum_val in fmt_map.items():
        if get_bool(config, "export", name, fallback=(name == "plaintext")):
            formats.append(enum_val)

    if not formats:
        logger.warning("No export formats enabled in config.ini [export] section")
        print("⚠  No export formats enabled in config.ini [export] section")
        return 1

    print(f"Formats:  {', '.join(f.value for f in formats)}")
    print(f"Source:   {transcript_dir}")
    print(f"Output:   {output_dir}")
    print()

    data_dir = PROJECT_ROOT / data_dir  # absolute path for metadata lookup
    results = export_transcripts(
        transcript_dir=transcript_dir,
        output_dir=output_dir,
        formats=formats,
        data_dir=data_dir,
    )

    if not results:
        print("⚠  No transcripts found to export")
        return 1

    failures = 0
    outcomes = 0
    for fmt_name, fmt_results in results.items():
        ok = sum(1 for r in fmt_results if r.status == "success")
        skip = sum(1 for r in fmt_results if r.status == "skipped")
        fail = sum(1 for r in fmt_results if r.status == "failed")
        failures += fail
        outcomes += len(fmt_results)
        print(f"  {fmt_name}: {ok} exported, {skip} skipped, {fail} failed")

    if failures or not outcomes:
        print("\n✗ Export incomplete")
        return 1
    print("\n✓ Export complete")
    return 0


def cmd_download(config: configparser.ConfigParser, _args: argparse.Namespace) -> int:
    """Download from YouTube using options from config.ini."""
    from scripts.download_channel import main as download_main

    # Build argv for the script
    argv = []

    if get_bool(config, "download", "transcripts", fallback=True):
        argv.append("--transcripts")
    if get_bool(config, "download", "audio", fallback=True):
        argv.append("--audio")
    if get_bool(config, "download", "video", fallback=False):
        argv.append("--video")
    if get_bool(config, "download", "resume", fallback=True):
        argv.append("--resume")

    cookies = get_str(config, "download", "cookies_from_browser")
    if cookies:
        argv.extend(["--cookies-from-browser", cookies])

    max_videos = get_int(config, "download", "max_videos", fallback=0)
    if max_videos > 0:
        argv.extend(["--max-videos", str(max_videos)])

    delay = get_int(config, "download", "delay", fallback=1)
    if delay != 1:
        argv.extend(["--delay", str(delay)])

    audio_format = get_str(config, "download", "audio_format", "mp3").strip() or "mp3"
    if audio_format != "mp3":
        argv.extend(["--audio-format", audio_format])

    video_quality = get_str(config, "download", "video_quality", "best").strip() or "best"
    if video_quality != "best":
        argv.extend(["--video-quality", video_quality])

    languages = get_str(config, "download", "transcript_languages", "en").strip()
    if languages and languages != "en":
        langs = [lang.strip() for lang in languages.split(",") if lang.strip()]
        if langs:
            argv.append("--languages")
            argv.extend(langs)

    # Pass the built arguments to the script's main function
    print(f"Running download_channel with args: {argv}")
    try:
        return download_main(argv)
    except SystemExit as exc:
        return exc.code
    except Exception:
        logger.exception("Download script failed")
        return 1


def _port_in_use(host: str, port: int) -> bool:
    """Check the selected bind addresses for an existing listener."""
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for family, kind, protocol, _, address in addresses:
        try:
            with socket.socket(family, kind, protocol) as probe:
                if os.name == "posix":
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind(address)
        except OSError as exc:
            if exc.errno == errno.EADDRINUSE:
                return True
            # Let Uvicorn handle other bind errors and unavailable addresses.
    return False


def _interface_bind(config: configparser.ConfigParser) -> tuple[str, int]:
    """Resolve the bind address and port for both the listener and its displayed URL."""
    host = os.getenv("HOST")
    if host is None:
        host = get_str(config, "interface", "host")
    port = os.getenv("PORT", "").strip() or get_str(config, "interface", "port").strip()
    return host.strip() or "127.0.0.1", int(port or "8000")


def _interface_url(host: str, port: int) -> str:
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def cmd_serve(config: configparser.ConfigParser, _args: argparse.Namespace) -> int:
    """Start the web interface."""
    import uvicorn

    from journal_utilities.interface.app import create_app

    try:
        host, port = _interface_bind(config)
        url = _interface_url(host, port)

        # An existing listener belongs to its owner; never kill or reclaim it.
        if _port_in_use(host, port):
            logger.error("%s is already occupied; listener left untouched", url)
            print(f"  ✗ {url} is occupied. Stop its owner explicitly or choose another port.")
            return 1

        print(f"Starting web interface at {url}")
        data_dir = PROJECT_ROOT / get_str(config, "general", "data_dir", "data/output")
        app = create_app(data_dir=data_dir, host=host, port=port)
        # log_config=None tells uvicorn to use the existing logging configuration
        # which allows our root logger (with FileHandler) to capture the logs.
        uvicorn.run(app, host=host, port=port, log_config=None)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception:
        logger.exception("Web interface failed")
        return 1


def cmd_test(_config: configparser.ConfigParser, _args: argparse.Namespace) -> int:
    """Run the test suite."""
    print("Running tests...\n")
    # Tests still run best in a separate process to avoid pollution
    cmd = ["uv", "run", "pytest", "tests/", "-v", "-m", "not live"]
    result = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    return result.returncode


def cmd_full(config: configparser.ConfigParser, _args: argparse.Namespace) -> int:
    """Run the full pipeline (download → export)."""
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║           Running Full Pipeline                            ║")
    print("╚══════════════════════════════════════════════════════════════╝\n")

    print("Step 1/2: Download")
    rc = cmd_download(config, _args)
    if rc != 0:
        print(f"\n✗ Download failed (exit code {rc})")
        return rc

    print("\nStep 2/2: Export")
    rc = cmd_export(config, _args)
    if rc != 0:
        print(f"\n✗ Export failed (exit code {rc})")
        return rc

    print("\n✓ Full pipeline complete")
    return 0


def cmd_journal_check(_config: configparser.ConfigParser, args: argparse.Namespace) -> int:
    """Run the read-only integrity gate for ActiveInferenceJournal."""
    from scripts.repair_split_transcripts import _session_output_paths, repair_journal
    from scripts.validate_journal import print_report, validate_journal

    from journal_utilities.release_assets import missing_release_inputs

    utilities = args.utilities.resolve()
    journal = args.journal.resolve()
    manifest = (args.manifest or utilities / "data/output/channel_videos.json").resolve()

    print(f"Journal: {journal}")
    print(f"Utilities: {utilities}")
    print(f"Manifest: {manifest}\n")
    report = validate_journal(journal, manifest, args.strict_manifest)
    print_report(report)
    if not report.ok:
        return 1

    missing = missing_release_inputs(utilities, _session_output_paths(journal))
    if missing:
        print(
            f"{len(missing)} release-hosted transcript JSON(s) are missing; "
            "the split-session check needs them.",
            file=sys.stderr,
        )
        for row in missing[:10]:
            print(f"  {row.path}", file=sys.stderr)
        if len(missing) > 10:
            print(f"  ... and {len(missing) - 10} more", file=sys.stderr)
        print("fetch them with: scripts/fetch_release_assets.sh corpus", file=sys.stderr)
        return 1

    try:
        stale_transcripts = repair_journal(journal, utilities, check=True)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: split transcript check failed: {exc}", file=sys.stderr)
        return 1
    if stale_transcripts:
        print("split transcript validation: FAIL", file=sys.stderr)
        return 1
    print("split transcript validation: PASS")
    return 0


def cmd_default(config: configparser.ConfigParser, args: argparse.Namespace) -> int:
    """Default pipeline: config → validate → export → test → serve.

    Runs when ``python run.py`` is invoked with **no** subcommand.
    Reads all settings from ``config.ini`` and performs every step
    with full terminal logging, real validation, and a clickable URL.

    Pipeline steps are individually configurable via ``[pipeline]``
    in ``config.ini``. Test failures block the web interface by default;
    set ``test_strict=false`` only for an intentional diagnostic run.
    """
    import time as _time

    t0 = _time.time()

    # ── Pipeline step flags (all default to True) ─────────────────
    run_config = get_bool(config, "pipeline", "config", fallback=True)
    run_validate = get_bool(config, "pipeline", "validate", fallback=True)
    run_export = get_bool(config, "pipeline", "export", fallback=True)
    run_tests = get_bool(config, "pipeline", "test", fallback=True)
    run_serve = get_bool(config, "pipeline", "serve", fallback=True)
    test_strict = get_bool(config, "pipeline", "test_strict", fallback=True)

    print("╔══════════════════════════════════════════════════════════════╗")
    print("║       Journal-Utilities — Default Pipeline                  ║")
    print("║       Running steps from config.ini [pipeline]              ║")
    print("╚══════════════════════════════════════════════════════════════╝\n")

    data_dir = get_str(config, "general", "data_dir", "data/output")

    step = 0
    enabled_steps = sum([run_config, run_validate, run_export, run_tests, run_serve])

    # ------------------------------------------------------------------
    # Step — Show configuration
    # ------------------------------------------------------------------
    if run_config:
        step += 1
        print("━" * 62)
        print(f"  Step {step}/{enabled_steps} ▸ Configuration")
        print("━" * 62)
        cmd_config(config, args)

    # ------------------------------------------------------------------
    # Step — Validate data directories & content
    # ------------------------------------------------------------------
    if run_validate:
        step += 1
        print("━" * 62)
        print(f"  Step {step}/{enabled_steps} ▸ Data Validation")
        print("━" * 62)

        data_root = PROJECT_ROOT / data_dir
        transcript_dir = data_root / "transcripts"
        audio_dir = data_root / "audio"

        issues: list[str] = []

        # Data root
        if data_root.is_dir():
            logger.info("✓ Data directory exists: %s", data_root)
            print(f"  ✓ Data directory: {data_root}")
        else:
            msg = f"Data directory missing: {data_root}"
            logger.warning("✗ %s", msg)
            issues.append(msg)
            print(f"  ✗ {msg}")

        # Transcripts
        if transcript_dir.is_dir():
            txt_files = list(transcript_dir.glob("*.txt"))
            logger.info("✓ Transcript directory: %d .txt files", len(txt_files))
            print(f"  ✓ Transcripts: {len(txt_files)} .txt files in {transcript_dir}")
            if not txt_files:
                issues.append("Transcript directory exists but contains no .txt files")
        else:
            msg = f"Transcript directory missing: {transcript_dir}"
            logger.warning("✗ %s", msg)
            issues.append(msg)
            print(f"  ✗ {msg}")

        # Audio
        if audio_dir.is_dir():
            audio_files = list(audio_dir.iterdir())
            audio_count = sum(1 for f in audio_files if f.is_file())
            logger.info("✓ Audio directory: %d files", audio_count)
            print(f"  ✓ Audio: {audio_count} files in {audio_dir}")
        else:
            logger.info("ℹ  Audio directory not found (optional): %s", audio_dir)
            print(f"  ℹ  Audio directory not found (optional): {audio_dir}")

        # Export output dir
        export_dir = PROJECT_ROOT / get_str(config, "export", "output_dir", "data/export")
        if export_dir.is_dir():
            logger.info("✓ Export output directory exists: %s", export_dir)
            print(f"  ✓ Export output directory: {export_dir}")
        else:
            logger.info("ℹ  Export output directory will be created: %s", export_dir)
            print(f"  ℹ  Export output directory will be created: {export_dir}")

        if issues:
            print(f"\n  ⚠  Validation found {len(issues)} issue(s):")
            for issue in issues:
                print(f"     • {issue}")
            print()
        else:
            print("\n  ✓ All validations passed\n")

    # ------------------------------------------------------------------
    # Step — Export transcripts
    # ------------------------------------------------------------------
    if run_export:
        step += 1
        print("━" * 62)
        print(f"  Step {step}/{enabled_steps} ▸ Export")
        print("━" * 62)
        rc = cmd_export(config, args)
        if rc != 0:
            logger.error("Export step failed: %d", rc)
            print(f"  ✗ Export failed (exit code {rc}) — aborting pipeline\n")
            return rc
        else:
            print()

    # ------------------------------------------------------------------
    # Step — Run tests (non-blocking unless test_strict = true)
    # ------------------------------------------------------------------
    if run_tests:
        step += 1
        print("━" * 62)
        print(f"  Step {step}/{enabled_steps} ▸ Tests")
        print("━" * 62)
        rc = cmd_test(config, args)
        if rc != 0:
            logger.warning("Test suite returned non-zero: %d", rc)
            print(f"  ⚠  Tests finished with failures (exit code {rc})")
            if test_strict:
                print("  ✗  test_strict=true — aborting pipeline\n")
                return rc
            print("  ℹ  Continuing to serve (test_strict=false)\n")
        else:
            print("  ✓ All tests passed\n")

    elapsed = _time.time() - t0

    # ------------------------------------------------------------------
    # Step — Serve web interface
    # ------------------------------------------------------------------
    if run_serve:
        step += 1
        print("━" * 62)
        print(f"  Step {step}/{enabled_steps} ▸ Web Interface")
        print("━" * 62)
        host, port = _interface_bind(config)
        display_host = "localhost" if host in ("0.0.0.0", "::") else host
        url = _interface_url(display_host, port)

        print(f"\n  Pipeline steps 1–{step - 1} completed in {elapsed:.1f}s")
        print("  Starting web interface...\n")
        print("╔══════════════════════════════════════════════════════════════╗")
        print(f"║  ➜  Open in browser: {url:<39}║")
        print("╚══════════════════════════════════════════════════════════════╝")
        print()
        logger.info("Starting web interface at %s", url)

        return cmd_serve(config, args)

    print(f"\n  Pipeline completed in {elapsed:.1f}s")
    return 0


# ---------------------------------------------------------------------------
# Gate arms — one entry point, the same commands CI runs
# ---------------------------------------------------------------------------

#: Arms `gate all` runs, in order: offline-safe and pre-push sized.
GATE_ARMS = ("lint", "format", "types", "test", "docs", "gnn")
#: Arms `gate report` measures: everything above plus the network/coverage arm.
GATE_REPORT_ARMS = ("lint", "format", "types", "test", "test-full", "docs", "gnn")
GATE_REPORT_PATH = PROJECT_ROOT / "docs" / "_generated" / "gate-arms.md"
GATE_BASELINE_PATH = PROJECT_ROOT / "docs" / "gate-baseline.json"
GATE_GNN_SCRIPT = PROJECT_ROOT / "scripts" / "gnn_conformance.py"
GATE_DOCS_SCRIPT = PROJECT_ROOT / "scripts" / "gate" / "check_docs.py"


def _gate_python() -> str:
    """Interpreter that owns the dev toolchain (the project venv when present)."""
    venv_python = _VENV_DIR / "bin" / "python"
    if venv_python.exists():
        return str(venv_python)
    return sys.executable


def _gnn_requirements() -> list[str]:
    """Install specs for the pinned parser, read from the pin by the check itself."""
    completed = subprocess.run(
        [_gate_python(), str(GATE_GNN_SCRIPT), "--requirements"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line.strip() for line in completed.stdout.splitlines() if line.strip()]


def _gnn_command() -> list[str]:
    """The `gnn` arm: pinned parser in a throwaway uv environment, no project sync."""
    import shutil

    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("uv is required for the gnn arm: https://docs.astral.sh/uv/")
    command = [uv, "run", "--no-project"]
    for requirement in _gnn_requirements():
        command += ["--with", requirement]
    command += ["python", str(GATE_GNN_SCRIPT)]
    return command


def gate_commands() -> dict[str, list[str]]:
    """Arm name -> exact argv. These are the only copies of the gate commands."""
    python = _gate_python()
    return {
        "lint": [python, "-m", "ruff", "check", "src/", "tests/", "scripts/"],
        "format": [python, "-m", "ruff", "format", "--check", "src/", "tests/", "scripts/"],
        "types": [python, "-m", "mypy", "src"],
        "test": [
            python,
            "-m",
            "pytest",
            "tests/",
            "-q",
            "-m",
            "not live",
            # Workers share one checkout; tests use tmp_path. Keep a file on
            # one worker so its live-download cases do not multiply.
            "-n",
            "auto",
            "--dist",
            "loadfile",
        ],
        # The CI selection (`CI=true`, same tests as `test`) plus coverage, so
        # the declared `[tool.coverage.report] fail_under` is actually measured.
        "test-cov": [
            python,
            "-m",
            "pytest",
            "tests/",
            "-q",
            "-m",
            "not live",
            "--cov=src",
            "--cov-report=term-missing",
            "-n",
            "auto",
            "--dist",
            "loadfile",
        ],
        "test-full": [
            python,
            "-m",
            "pytest",
            "tests/",
            "-q",
            "-m",
            "live or not live",
            "--cov=src",
            "--cov-report=term-missing",
            "-n",
            "auto",
            "--dist",
            "loadfile",
        ],
        "docs": [python, str(GATE_DOCS_SCRIPT)],
        "gnn": _gnn_command(),
    }


def gate_env(arm: str) -> dict[str, str]:
    """Environment for one arm.

    `test` mirrors a hosted runner: the live YouTube tests skip
    themselves when `CI` is set (see `tests/journal_utilities/_live_youtube.py`),
    so the default arm is the same selection CI exercises. `test-cov` is that
    same selection under coverage. `test-full` removes `CI` on purpose — it must
    run every test this host can reach even when the caller's shell (or this very
    session) exports `CI=true`.
    """
    env = dict(os.environ)
    if arm in {"test", "test-cov"}:
        env["CI"] = "true"
    elif arm == "test-full":
        env.pop("CI", None)
    return env


#: How each arm's environment differs from the caller's; also printed by `report`.
GATE_ENV_NOTES = {
    "test": "sets `CI=true`",
    "test-cov": "sets `CI=true`",
    "test-full": "unsets `CI`",
}


def _toolchain_problem(python: str) -> str:
    """Explain how to provision the dev toolchain, or ``""`` when it is present."""
    probe = subprocess.run(
        [python, "-c", "import pytest, ruff, mypy"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode == 0:
        return ""
    return (
        f"{python} is missing the dev toolchain (pytest, ruff, mypy).\n"
        "Provision it with: uv sync --frozen --extra rag --extra interface "
        "--extra export --dev"
    )


def _gate_summary(output: str) -> str:
    """One line that says what the arm concluded, shortened for the terminal."""
    return _gate_verdict(output)[:160]


def _gate_verdict(output: str) -> str:
    """The whole line that says what the arm concluded."""
    import re

    interesting = re.compile(
        r'passed|failed|error|Success|All checks|already formatted|^OK:|"result": "'
    )
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in reversed(lines):
        if interesting.search(line):
            return line
    return lines[-1] if lines else ""


def _run_gate_arm(arm: str, command: list[str]) -> tuple[int, float, str]:
    """Run one arm from the repository root; return (exit code, seconds, output)."""
    import time as _time

    started = _time.perf_counter()
    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        env=gate_env(arm),
        capture_output=True,
        text=True,
    )
    return completed.returncode, _time.perf_counter() - started, completed.stdout + completed.stderr


def _git_revision() -> str:
    """Short HEAD, or `unknown` when git is unavailable."""
    completed = subprocess.run(
        ["git", "-C", str(PROJECT_ROOT), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout.strip() or "unknown"


def _display_command(command: list[str]) -> str:
    """Shell-quoted arm command with repository paths made relative."""
    import shlex

    root = str(PROJECT_ROOT)
    relative = [part.replace(root + os.sep, "./").replace(root, ".") for part in command]
    return shlex.join(relative)


def _load_gate_baseline(path: Path) -> dict[str, tuple[str | None, float | None, str | None]]:
    """Recorded pre-gate command, wall time and summary per arm (empty when absent)."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    arms = document.get("arms") if isinstance(document, dict) else None
    if not isinstance(arms, dict):
        return {}
    recorded: dict[str, tuple[str | None, float | None, str | None]] = {}
    for name, entry in arms.items():
        if not isinstance(name, str) or not isinstance(entry, dict):
            continue
        command = entry.get("command")
        seconds = entry.get("wall_seconds")
        summary = entry.get("summary")
        recorded[name] = (
            command if isinstance(command, str) else None,
            float(seconds) if isinstance(seconds, (int, float)) else None,
            summary if isinstance(summary, str) else None,
        )
    return recorded


def _load_gate_comparison(path: Path) -> tuple[float, float, str] | None:
    """The same-command comparison recorded beside the baseline arms."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    comparison = document.get("same_command_comparison") if isinstance(document, dict) else None
    if not isinstance(comparison, dict):
        return None
    before, after = comparison.get("before_wall_seconds"), comparison.get("after_wall_seconds")
    summary = comparison.get("summary")
    if not isinstance(before, (int, float)) or not isinstance(after, (int, float)):
        return None
    return float(before), float(after), summary if isinstance(summary, str) else ""


def _arm_evidence(output: str) -> tuple[str, str]:
    """The result line an arm printed, and its coverage total when it reported one."""
    import re

    result, coverage = "", ""
    for line in output.splitlines():
        stripped = line.strip()
        outcome = re.match(r"^=+ (?P<result>.*\b(?:passed|failed|error)\b.*?) =+$", stripped)
        if outcome:
            result = outcome.group("result").strip()
            continue
        total = re.match(r"^TOTAL\s+(?P<row>.+)$", stripped)
        if total:
            coverage = "TOTAL " + total.group("row").strip()
    if result:
        return result, coverage
    return _gate_verdict(output), coverage


def _seconds(value: float | None) -> str:
    """A wall time for the report, or an em dash when it was never measured."""
    return "—" if value is None else f"{value:.2f}"


def _write_gate_report(commands: dict[str, list[str]]) -> int:
    """Measure every arm once and regenerate docs/_generated/gate-arms.md."""
    import platform
    from datetime import UTC, datetime

    # The `docs` arm validates links, including the links to this file: give the
    # path a truthful "in progress" body before measuring so a fresh report cannot
    # fail on its own output.
    GATE_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    GATE_REPORT_PATH.write_text(
        "# Gate arms — measured wall time\n\n"
        "> Measurement in progress; re-run `uv run python run.py gate report`.\n",
        encoding="utf-8",
    )

    baseline = _load_gate_baseline(GATE_BASELINE_PATH)
    comparison = _load_gate_comparison(GATE_BASELINE_PATH)
    measured = {arm: _run_gate_arm(arm, commands[arm]) for arm in GATE_REPORT_ARMS}
    uv_version = subprocess.run(
        ["uv", "--version"], capture_output=True, text=True, check=False
    ).stdout.strip()

    lines = [
        "# Gate arms — measured wall time",
        "",
        "<!-- generated by `uv run python run.py gate report`; never hand-edit a number here -->",
        "",
        "One run per arm on the host below. `test` is the CI selection (live-network",
        "download tests skip when `CI` is set); `test-full` runs everything this host can",
        "reach, including those network downloads, so its time varies with the network.",
        "Runs are warm-cache: the mypy and uv caches from earlier runs are reused, which",
        "flatters `types` and `gnn` relative to their first run after a change.",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Host | `{platform.platform()}` |",
        f"| Python | `{sys.version.split()[0]}` |",
        f"| uv | `{uv_version or 'not installed'}` |",
        f"| Commit | `{_git_revision()}` |",
        f"| Measured | {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')} |",
        "",
        "## Before and after",
        "",
        "Before values are the recorded observations in "
        "[`../gate-baseline.json`](../gate-baseline.json): the same checks run as raw",
        "commands before the gate entry point existed. An em dash means the check did not",
        "exist, so no honest comparison is possible.",
        "",
        "| Arm | Before (s) | After (s) | Δ (s) | After result |",
        "| --- | --- | --- | --- | --- |",
    ]
    for arm in GATE_REPORT_ARMS:
        code, seconds, output = measured[arm]
        _before_command, before_seconds, _before_summary = baseline.get(arm, (None, None, None))
        delta = "—" if before_seconds is None else f"{seconds - before_seconds:+.2f}"
        result, _coverage = _arm_evidence(output)
        status = "pass" if code == 0 else f"**fail (exit {code})**"
        lines.append(
            f"| `{arm}` | {_seconds(before_seconds)} | {seconds:.2f} | {delta} "
            f"| {status}{': ' + result if result else ''} |"
        )

    lines += [
        "",
        "## Test evidence",
        "",
        "| Arm | Result | Coverage |",
        "| --- | --- | --- |",
    ]
    for arm in GATE_REPORT_ARMS:
        _code, _seconds_taken, output = measured[arm]
        result, coverage = _arm_evidence(output)
        lines.append(f"| `{arm}` | {result or '—'} | {coverage or '—'} |")

    if comparison is not None:
        before, after, summary = comparison
        lines += [
            "",
            "## Same command, coverage removed",
            "",
            f"`{summary or 'measured command'}`: {before:.2f} s → {after:.2f} s measured",
            "back-to-back, which isolates the effect of taking `--cov=src` out of pytest's",
            "`addopts` from run-to-run variance.",
        ]

    lines += [
        "",
        "## Commands",
        "",
        "| Arm | After command | Environment | Before command |",
        "| --- | --- | --- | --- |",
    ]
    for arm in GATE_REPORT_ARMS:
        before_command = baseline.get(arm, (None, None, None))[0]
        environment = GATE_ENV_NOTES.get(arm, "inherits the caller's")
        lines.append(
            f"| `{arm}` | `{_display_command(commands[arm])}` | {environment} "
            f"| {f'`{before_command}`' if before_command else '—'} |"
        )

    GATE_REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {GATE_REPORT_PATH.relative_to(PROJECT_ROOT)}")
    return 0 if all(code == 0 for code, _s, _o in measured.values()) else 1


def cmd_gate(_config: configparser.ConfigParser, args: argparse.Namespace) -> int:
    """Run gate arms by name (see `docs/RUN_GUIDE.md`)."""
    import shlex

    selected: list[str] = args.arms or ["all"]
    commands = gate_commands()

    if "report" in selected:
        return _write_gate_report(commands)

    arms = list(GATE_ARMS) if "all" in selected else selected
    unknown = [arm for arm in arms if arm not in commands]
    if unknown:
        print(
            f"Unknown gate arm(s): {', '.join(unknown)}\n"
            f"Choose from: {', '.join(GATE_ARMS)}, all, report",
            file=sys.stderr,
        )
        return 2

    if {"lint", "format", "types", "test", "test-cov", "test-full"}.intersection(arms):
        problem = _toolchain_problem(_gate_python())
        if problem:
            print(problem, file=sys.stderr)
            return 2

    failures: list[str] = []
    for arm in arms:
        print(f"\n▸ gate {arm}: {shlex.join(commands[arm])}", flush=True)
        code, seconds, output = _run_gate_arm(arm, commands[arm])
        print(f"  {'ok  ' if code == 0 else 'FAIL'} {seconds:6.2f}s  {_gate_summary(output)}")
        if code != 0:
            failures.append(arm)
            print(output)

    if failures:
        print(f"\nFailed arm(s): {', '.join(failures)}")
        return 1
    print(f"\nAll {len(arms)} gate arm(s) passed")
    return 0


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="Journal-Utilities — Pipeline runner (reads config.ini)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=CONFIG_PATH,
        help="Path to config.ini (default: %(default)s)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        help="Override log level from config.ini",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    subparsers.add_parser("config", help="Show current configuration")
    subparsers.add_parser("export", help="Export transcripts (formats from config.ini)")
    subparsers.add_parser("download", help="Download from YouTube (options from config.ini)")
    subparsers.add_parser("serve", help="Start the web interface")
    subparsers.add_parser("test", help="Run the test suite")
    subparsers.add_parser("full", help="Run the full pipeline (download → export)")
    gate = subparsers.add_parser(
        "gate",
        help="Run gate arms (lint, format, types, test, test-full, docs, gnn)",
    )
    gate.add_argument(
        "arms",
        nargs="*",
        help="Arms to run (default: all). Also available: report (rewrites the timing doc)",
    )
    journal_check = subparsers.add_parser(
        "journal-check", help="Validate a sibling ActiveInferenceJournal checkout"
    )
    journal_check.add_argument(
        "--journal",
        type=Path,
        default=PROJECT_ROOT.parent / "ActiveInferenceJournal",
        help="ActiveInferenceJournal checkout (default: %(default)s)",
    )
    journal_check.add_argument(
        "--utilities",
        type=Path,
        default=PROJECT_ROOT,
        help="Journal-Utilities checkout containing the manifest (default: %(default)s)",
    )
    journal_check.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Override the channel manifest path",
    )
    journal_check.add_argument(
        "--strict-manifest",
        action="store_true",
        help="Treat canonical journal IDs absent from the manifest as errors",
    )

    return parser


COMMAND_MAP = {
    "config": cmd_config,
    "export": cmd_export,
    "download": cmd_download,
    "serve": cmd_serve,
    "test": cmd_test,
    "full": cmd_full,
    "journal-check": cmd_journal_check,
    "gate": cmd_gate,
}


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, load config, dispatch to subcommand."""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Load config
    config = load_config(args.config)

    # Configure logging
    log_level = args.log_level or get_str(config, "general", "log_level", "INFO")

    # Setup root logger with both StreamHandler and FileHandler
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S"
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # File handler (repo-wide log.txt)
    file_handler = logging.FileHandler(PROJECT_ROOT / "log.txt", mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    if not args.command:
        return cmd_default(config, args)

    handler = COMMAND_MAP.get(args.command)
    if handler is None:
        parser.print_help()
        return 1

    return handler(config, args)


if __name__ == "__main__":
    sys.exit(main())
