"""Check installed distribution identity without changing schema or API versions."""

import os
import tomllib
from datetime import date
from importlib.metadata import version
from pathlib import Path

from journal_utilities import __version__


def test_calendar_distribution_identity() -> None:
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    release = version(project["name"])
    assert release == project["version"] == __version__
    citation = (root / "CITATION.cff").read_text(encoding="utf-8")
    assert f'version: "{release}"' in citation.splitlines()
    components = release.split(".")
    assert len(components) in (3, 4)
    assert all(p.isdecimal() and str(int(p)) == p and int(p) > 0 for p in components)
    day = date(*map(int, components[:3]))
    tag = f"v{day:%Y.%m.%d}"
    if len(components) == 4:
        tag += f".{components[3]}"
    if os.getenv("GITHUB_REF_TYPE") == "tag":
        assert os.environ["GITHUB_REF_NAME"] == tag
