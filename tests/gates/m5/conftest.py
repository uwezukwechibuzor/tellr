"""M5 gate conftest — repo paths."""
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).parents[3]
GATEWAY_DIR = REPO_ROOT / "services" / "gateway"
EXTENSION_DIR = REPO_ROOT / "apps" / "extension"
