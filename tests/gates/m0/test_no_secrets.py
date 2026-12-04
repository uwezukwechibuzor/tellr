"""
Gate M0:
  1. gitleaks finds no secrets in the repo.
  2. .env.example lists every env var that the codebase reads.
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]

# Patterns that read env vars in each language
ENV_READ_PATTERNS = [
    # Python: os.getenv("FOO"), os.environ["FOO"], os.environ.get("FOO")
    r'os\.(?:getenv|environ(?:\.get)?)\(["\']([A-Z_][A-Z0-9_]+)["\']',
    # Go: os.Getenv("FOO"), viper.GetString("FOO")
    r'os\.Getenv\(["\']([A-Z_][A-Z0-9_]+)["\']',
    r'viper\.GetString\(["\']([A-Z_][A-Z0-9_]+)["\']',
    # TypeScript/JS: process.env.FOO, process.env["FOO"]
    r'process\.env(?:\.["\']?([A-Z_][A-Z0-9_]+)["\']?|\[["\']([A-Z_][A-Z0-9_]+)["\'])',
]

# Source directories to scan (excludes generated files, test fixtures, node_modules)
SCAN_DIRS = [
    "services",
    "apps",
    "packages/contracts/codegen",
    "scripts",
]

# Env vars that are infrastructure-only (set in docker-compose, not in app code)
# and therefore may appear only in .env.example but not in source scans — that's OK.
INFRA_ONLY_VARS = {
    "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "POSTGRES_PORT",
    "REDIS_PORT", "NATS_PORT", "NATS_MONITOR_PORT",
    "MINIO_API_PORT", "MINIO_CONSOLE_PORT",
    "OTEL_GRPC_PORT", "OTEL_HTTP_PORT",
    "TEMPO_HTTP_PORT", "PROMETHEUS_PORT", "GRAFANA_PORT",
    "LANGFUSE_PORT", "LANGFUSE_NEXTAUTH_SECRET", "LANGFUSE_SALT",
    "LANGFUSE_INIT_ORG_ID", "LANGFUSE_INIT_ORG_NAME",
    "MINIO_ROOT_USER", "MINIO_ROOT_PASSWORD",
    "GF_AUTH_ANONYMOUS_ENABLED", "GF_AUTH_ANONYMOUS_ORG_ROLE",
    "GF_AUTH_DISABLE_LOGIN_FORM", "GF_FEATURE_TOGGLES_ENABLE",
}


def scan_env_var_references() -> set[str]:
    """Scan source files for environment variable references."""
    found: set[str] = set()
    combined_pattern = "|".join(f"(?:{p})" for p in ENV_READ_PATTERNS)
    regex = re.compile(combined_pattern)

    extensions = {".py", ".go", ".ts", ".tsx", ".js", ".mjs", ".mts"}
    for scan_dir in SCAN_DIRS:
        base = REPO_ROOT / scan_dir
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path.suffix not in extensions:
                continue
            if any(part in ("node_modules", ".venv", "__pycache__", "gen") for part in path.parts):
                continue
            try:
                text = path.read_text(errors="ignore")
                for match in regex.finditer(text):
                    # get first non-None group
                    var = next((g for g in match.groups() if g), None)
                    if var:
                        found.add(var)
            except Exception:
                pass
    return found


def parse_env_example() -> set[str]:
    """Parse .env.example and return all defined variable names."""
    env_path = REPO_ROOT / ".env.example"
    assert env_path.exists(), ".env.example not found"
    names: set[str] = set()
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            var = line.split("=", 1)[0].strip()
            if var:
                names.add(var)
    return names


def _find_gitleaks() -> str:
    """Return the gitleaks executable path, checking PATH and common install dirs."""
    import shutil
    if exe := shutil.which("gitleaks"):
        return exe
    for candidate in [
        Path.home() / "bin" / "gitleaks",
        Path.home() / ".local" / "bin" / "gitleaks",
        Path("/usr/local/bin/gitleaks"),
    ]:
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError(
        "gitleaks not found on PATH or in ~/bin, ~/.local/bin, /usr/local/bin.\n"
        "Install it: https://github.com/gitleaks/gitleaks/releases"
    )


def test_no_secrets() -> None:
    """gitleaks must find no secrets in the repo."""
    gitleaks = _find_gitleaks()
    git_dir = REPO_ROOT / ".git"
    if git_dir.exists():
        cmd = [gitleaks, "detect", "--source", str(REPO_ROOT),
               "--config", str(REPO_ROOT / ".gitleaks.toml"),
               "--redact", "--exit-code", "1", "--no-banner"]
    else:
        cmd = [gitleaks, "detect", "--source", str(REPO_ROOT),
               "--config", str(REPO_ROOT / ".gitleaks.toml"),
               "--no-git", "--redact", "--exit-code", "1", "--no-banner"]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert result.returncode == 0, (
        "gitleaks found secrets in the repo!\n"
        f"stdout: {result.stdout}\nstderr: {result.stderr}"
    )


def test_env_example_complete() -> None:
    """Every env var read in source code must appear in .env.example."""
    referenced = scan_env_var_references()
    documented = parse_env_example()

    # Env vars referenced in code but not in .env.example (excluding infra-only)
    missing = referenced - documented - INFRA_ONLY_VARS

    assert not missing, (
        "These env vars are read in source code but missing from .env.example:\n"
        + "\n".join(f"  {v}" for v in sorted(missing))
        + "\n\nAdd them to .env.example with safe example values."
    )
