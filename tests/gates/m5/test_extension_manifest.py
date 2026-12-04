"""Gate M5: Chrome extension manifest.json is a valid MV3 manifest."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]
EXTENSION_DIR = REPO_ROOT / "apps" / "extension"
MANIFEST_PATH = EXTENSION_DIR / "manifest.json"


@pytest.fixture(scope="module")
def manifest() -> dict:
    assert MANIFEST_PATH.is_file(), f"manifest.json not found at {MANIFEST_PATH}"
    return json.loads(MANIFEST_PATH.read_text())


def test_manifest_exists() -> None:
    assert MANIFEST_PATH.is_file()


def test_manifest_version_is_3(manifest: dict) -> None:
    assert manifest.get("manifest_version") == 3, (
        f"manifest_version must be 3 (MV3), got {manifest.get('manifest_version')!r}"
    )


def test_manifest_has_name(manifest: dict) -> None:
    name = manifest.get("name", "")
    assert isinstance(name, str) and len(name) > 0, "manifest must have a non-empty name"


def test_manifest_has_version(manifest: dict) -> None:
    version = manifest.get("version", "")
    assert isinstance(version, str) and len(version) > 0
    # Must be a valid Chrome extension version (N.N.N.N)
    parts = version.split(".")
    assert 1 <= len(parts) <= 4, f"version {version!r} must have 1–4 dot-separated parts"
    for part in parts:
        assert part.isdigit(), f"version part {part!r} must be numeric"


def test_manifest_has_background_service_worker(manifest: dict) -> None:
    bg = manifest.get("background", {})
    assert "service_worker" in bg, "background.service_worker missing"
    assert bg.get("type") == "module", "background.type must be 'module' for ES modules"


def test_manifest_has_side_panel(manifest: dict) -> None:
    sp = manifest.get("side_panel", {})
    assert "default_path" in sp, "side_panel.default_path missing"
    assert sp["default_path"].endswith(".html"), "side_panel.default_path must point to an HTML file"


def test_manifest_permissions_include_required(manifest: dict) -> None:
    perms = set(manifest.get("permissions", []))
    required = {"storage", "sidePanel"}
    missing = required - perms
    assert not missing, f"manifest is missing required permissions: {missing}"


def test_manifest_no_all_urls_host_permission(manifest: dict) -> None:
    """Extension must NOT request <all_urls> (per AGENTS.md §9)."""
    host_perms = manifest.get("host_permissions", [])
    assert "<all_urls>" not in host_perms, "Extension must not request <all_urls>"


def test_manifest_no_webrequest_blocking(manifest: dict) -> None:
    """Extension must not use blocking webRequest (per AGENTS.md §9)."""
    perms = manifest.get("permissions", [])
    assert "webRequestBlocking" not in perms, "Extension must not use webRequestBlocking"


def test_manifest_host_permissions_scoped_to_meeting_platforms(manifest: dict) -> None:
    """Host permissions should cover Meet/Zoom/Teams only."""
    host_perms = manifest.get("host_permissions", [])
    allowed_domains = {"meet.google.com", "zoom.us", "teams.microsoft.com"}
    for perm in host_perms:
        # Extract domain from permission pattern like https://meet.google.com/*
        perm_clean = perm.replace("https://", "").replace("*.", "").rstrip("/*")
        assert any(perm_clean == d or perm_clean.endswith("." + d) for d in allowed_domains), (
            f"Unexpected host_permission {perm!r} — only meeting-platform domains are allowed"
        )


def test_extension_source_files_exist() -> None:
    for f in ("src/types.ts", "src/background.ts", "src/sidepanel.html", "src/sidepanel.ts"):
        path = EXTENSION_DIR / f
        assert path.is_file(), f"{f} missing from apps/extension/"


def test_extension_has_tsconfig(manifest: dict) -> None:  # noqa: ARG001
    assert (EXTENSION_DIR / "tsconfig.json").is_file()


def test_extension_has_vite_config(manifest: dict) -> None:  # noqa: ARG001
    assert (EXTENSION_DIR / "vite.config.ts").is_file()
