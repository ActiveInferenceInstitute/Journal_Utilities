"""Check the frozen dependency selections without installing models or GPU wheels."""

import shlex
import subprocess
import tomllib
from functools import cache
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[2]
SPEAKER = {"faster-whisper", "ctranslate2", "pyannote-audio", "torchaudio", "torchcodec"}
LOCAL = {"mlx", "mlx-metal", "mlx-whisper"}


@cache
def _export(extra: str) -> list[Requirement]:
    command = [
        "uv",
        "export",
        "--offline",
        "--locked",
        "--no-dev",
        "--no-emit-project",
        "--no-header",
        "--no-annotate",
        "--no-hashes",
    ]
    if extra:
        command.extend(["--extra", extra])
    text = subprocess.check_output(command, cwd=ROOT, text=True, timeout=30)
    return [Requirement(line) for line in text.splitlines() if line and not line.startswith("#")]


def _resolve(extra: str, environment: dict[str, str]) -> dict[str, Version]:
    graph = {}
    for requirement in _export(extra):
        if requirement.marker and not requirement.marker.evaluate(environment):
            continue
        assert requirement.name not in graph
        (pin,) = requirement.specifier
        assert pin.operator == "=="
        graph[requirement.name] = Version(pin.version)
    return graph


@pytest.mark.parametrize("python", ["3.12", "3.13", "3.14", "3.15"])
@pytest.mark.parametrize(
    ("system", "machine", "build"),
    [("darwin", "arm64", None), ("linux", "aarch64", "cpu"), ("linux", "x86_64", "cu126")],
)
def test_frozen_transcription_profiles(python, system, machine, build):
    environment = {
        "python_version": python,
        "python_full_version": f"{python}.0",
        "sys_platform": system,
        "platform_system": "Darwin" if system == "darwin" else "Linux",
        "platform_machine": machine,
    }

    base = _resolve("", environment)
    speaker = _resolve("transcribe", environment)
    local = _resolve("transcribe-local", environment)
    assert not (SPEAKER | LOCAL | {"torch"}) & base.keys()
    assert not {"whisperx", "torchvision"} & (base.keys() | speaker.keys() | local.keys())
    assert base.items() <= speaker.items()
    assert base.items() <= local.items()
    if python == "3.15":
        assert speaker == base
    else:
        assert SPEAKER <= speaker.keys()
        assert not LOCAL & speaker.keys()
        assert speaker["torch"] >= Version("2.13.0")
        for package in ("torch", "torchaudio", "torchcodec"):
            assert speaker[package].local == build
    if system == "darwin":
        assert LOCAL <= local.keys()
        assert not SPEAKER & local.keys()
        assert local["torch"] >= Version("2.13.0")
        assert local["torch"].local is None
    else:
        assert local == base


@pytest.mark.parametrize(("system", "machine"), [("darwin", "x86_64"), ("linux", "arm64")])
def test_local_profile_requires_both_macos_and_apple_silicon(system, machine):
    environment = {"sys_platform": system, "platform_machine": machine}
    assert _resolve("transcribe-local", environment) == _resolve("", environment)


def test_pytorch_builds_use_canonical_indexes():
    with (ROOT / "uv.lock").open("rb") as lock:
        packages = tomllib.load(lock)["package"]
    for package in packages:
        if package["name"] in {"torch", "torchaudio", "torchcodec"}:
            build = Version(package["version"]).local
            index = (
                f"https://download.pytorch.org/whl/{build}" if build else "https://pypi.org/simple"
            )
            assert package["source"] == {"registry": index}


@pytest.mark.parametrize(
    ("target", "extras"),
    [
        ("install-dev", {"rag", "interface", "export", "youtube"}),
        ("transcribe", {"transcribe-local"}),
    ],
)
def test_make_selects_only_the_requested_profile(tmp_path, target, extras):
    # Run in an empty directory so Make never includes a developer's .env.
    plan = subprocess.check_output(
        ["make", "-n", "-f", str(ROOT / "Makefile"), target], cwd=tmp_path, text=True, timeout=10
    )
    (command,) = [shlex.split(line) for line in plan.splitlines() if line.startswith("uv ")]
    assert "--frozen" in command and "--all-extras" not in command
    assert {command[i + 1] for i, arg in enumerate(command) if arg == "--extra"} == extras
    if target == "install-dev":
        assert command[:2] == ["uv", "sync"] and "--dev" in command
    else:
        assert command[:2] == ["uv", "run"]
        assert command[-2:] == ["python", "scripts/transcribe_missing.py"]
