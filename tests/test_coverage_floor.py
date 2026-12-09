"""Guard the ``test-full`` coverage floor recorded by issue 004.

The #81 receipt measured ``TOTAL 5156 2025 61%`` after the #49 receipt had
``TOTAL 4780 1039 78%``. ``fail_under`` makes pytest-cov fail the arm below the
floor; this test keeps both halves of the guard from being removed silently.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from run import gate_commands

#: 61% (the #81 receipt) minus 2, per issue 004's proposal. Raise it when the
#: regressed modules are covered; never lower it without updating issue 004.
FLOOR = 59


def test_test_full_enforces_a_coverage_floor() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    floor = config["tool"]["coverage"]["report"]["fail_under"]
    assert isinstance(floor, int)
    assert floor >= FLOOR
    assert "--cov=src" in gate_commands()["test-full"]
