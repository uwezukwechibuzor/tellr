"""Gate M3 shared fixtures."""
from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]
GOLDEN_001 = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"
