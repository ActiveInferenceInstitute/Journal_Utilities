"""Select tests that make live requests to YouTube."""

import os

import pytest

live_youtube = pytest.mark.skipif(
    os.environ.get("CI", "").lower() == "true",
    reason="live YouTube requests require upstream access. Run gate test-full.",
)
