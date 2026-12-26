"""Guard the coverage floor the gate selection actually measures.

The floor was 59, the default-sync figure, and the CI arm ran no coverage at
all, so the merge gate never enforced it. The ``test-cov`` arm now runs the
same selection as CI under ``--cov``; on its exact selection the measurement
is 77.96968628833275% (939 passed, 21 skipped; 77.97 at precision 2). The
floor is that exact value, because the comparison uses the raw percentage and
a rounded-up floor would reject the measurement it came from. This test keeps
the floor and the arm from drifting apart silently.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from run import gate_commands

#: Measured 2026-12-23 on the CI selection with every extra installed:
#: Exact measured value (939 passed, 21 skipped); raise it only with a new measurement.
FLOOR = 77.96968628833275


def test_ci_arm_enforces_a_coverage_floor() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    floor = config["tool"]["coverage"]["report"]["fail_under"]
    assert isinstance(floor, (int, float))
    assert floor >= FLOOR
    commands = gate_commands()
    # CI runs test-cov; test-full is not the merge gate. Both must measure the
    # declared floor so removing coverage from the CI arm cannot pass silently.
    assert "--cov=src" in commands["test-cov"]
    assert "--cov=src" in commands["test-full"]
    assert "-m" in commands["test-cov"] and "not live" in commands["test-cov"]
