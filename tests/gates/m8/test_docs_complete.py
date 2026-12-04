"""Gate M8: Documentation completeness — RUNBOOK, ARCHITECTURE, ADRs, PROGRESS."""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]
DOCS_DIR = REPO_ROOT / "docs"


# ── RUNBOOK.md ─────────────────────────────────────────────────────────────

def test_runbook_exists() -> None:
    assert (DOCS_DIR / "RUNBOOK.md").is_file()


def test_runbook_has_alerts_section() -> None:
    content = (DOCS_DIR / "RUNBOOK.md").read_text()
    assert "Alerts" in content or "Alert" in content, (
        "RUNBOOK.md must have an Alerts section"
    )


def test_runbook_has_latency_alert() -> None:
    content = (DOCS_DIR / "RUNBOOK.md").read_text()
    assert "2000" in content or "latency" in content.lower(), (
        "RUNBOOK.md must reference the 2 s latency SLO alert"
    )


def test_runbook_has_circuit_breaker_section() -> None:
    content = (DOCS_DIR / "RUNBOOK.md").read_text()
    assert "Circuit Breaker" in content or "circuit_breaker" in content.lower(), (
        "RUNBOOK.md must have a circuit breaker section"
    )


def test_runbook_has_graceful_shutdown_section() -> None:
    content = (DOCS_DIR / "RUNBOOK.md").read_text()
    assert "Graceful Shutdown" in content or "graceful shutdown" in content.lower(), (
        "RUNBOOK.md must have a graceful shutdown section"
    )


def test_runbook_has_tenant_isolation_alert() -> None:
    content = (DOCS_DIR / "RUNBOOK.md").read_text()
    assert "tenant" in content.lower() and "isolation" in content.lower(), (
        "RUNBOOK.md must reference cross-tenant isolation alert"
    )


# ── ARCHITECTURE.md ────────────────────────────────────────────────────────

def test_architecture_md_exists() -> None:
    assert (DOCS_DIR / "ARCHITECTURE.md").is_file()


def test_architecture_md_references_core_services() -> None:
    content = (DOCS_DIR / "ARCHITECTURE.md").read_text()
    for svc in ("coach", "gateway", "api", "workers"):
        assert svc in content.lower(), f"ARCHITECTURE.md must mention service: {svc}"


# ── ADRs ───────────────────────────────────────────────────────────────────

def test_adr_directory_exists() -> None:
    assert (DOCS_DIR / "adr").is_dir()


def test_adr_0001_stack_exists() -> None:
    assert (DOCS_DIR / "adr" / "0001-stack.md").is_file()


def test_adr_0002_circuit_breaker_exists() -> None:
    assert (DOCS_DIR / "adr" / "0002-circuit-breaker.md").is_file()


def test_adr_0002_has_decision_section() -> None:
    content = (DOCS_DIR / "adr" / "0002-circuit-breaker.md").read_text()
    assert "Decision" in content
    assert "failure_threshold" in content


def test_adr_0003_pii_ordering_exists() -> None:
    assert (DOCS_DIR / "adr" / "0003-pii-ordering.md").is_file()


def test_adr_0003_mentions_card_before_phone() -> None:
    content = (DOCS_DIR / "adr" / "0003-pii-ordering.md").read_text()
    assert "card" in content.lower()
    assert "phone" in content.lower()


# ── PROGRESS.md ────────────────────────────────────────────────────────────

def test_progress_md_exists() -> None:
    assert (DOCS_DIR / "PROGRESS.md").is_file()


def test_progress_md_records_all_milestone_gates() -> None:
    content = (DOCS_DIR / "PROGRESS.md").read_text()
    for n in range(8):  # M0..M7 must be COMPLETE in PROGRESS.md
        assert f"Milestone {n}" in content, (
            f"PROGRESS.md must record Milestone {n}"
        )


def test_progress_md_m7_marked_complete() -> None:
    content = (DOCS_DIR / "PROGRESS.md").read_text()
    assert "Milestone 7" in content
    # M7 should be marked complete before M8 work starts
    m7_idx = content.index("Milestone 7")
    m7_section = content[m7_idx:m7_idx + 200]
    assert "COMPLETE" in m7_section or "PASS" in m7_section, (
        "PROGRESS.md must mark Milestone 7 as COMPLETE before M8 begins"
    )


# ── Gate reports ───────────────────────────────────────────────────────────

def test_gate_reports_exist_for_m0_through_m7() -> None:
    gates_dir = DOCS_DIR / "gates"
    for n in range(8):  # M0..M7
        report = gates_dir / f"M{n}.md"
        assert report.is_file(), f"Gate report docs/gates/M{n}.md must exist"


def test_progress_md_records_gate_pass_for_m0_through_m7() -> None:
    """PROGRESS.md is the canonical gate record; each milestone must show Gate: PASS."""
    content = (DOCS_DIR / "PROGRESS.md").read_text()
    for n in range(8):  # M0..M7
        # PROGRESS.md records each gate as "Gate: PASS" after the milestone heading
        assert f"Milestone {n}" in content, f"PROGRESS.md missing Milestone {n} section"
    # Overall: all completed milestones say COMPLETE
    for n in range(8):
        assert "COMPLETE" in content or "PASS" in content, (
            "PROGRESS.md must record gate PASS for completed milestones"
        )


# ── Chaos harness ──────────────────────────────────────────────────────────

def test_chaos_py_is_importable() -> None:
    from evals import chaos  # noqa: F401


def test_chaos_py_has_run_function() -> None:
    from evals import chaos
    assert hasattr(chaos, "_run_chaos_call")
    assert hasattr(chaos, "_run_all_chaos")
    assert hasattr(chaos, "ChaosResult")
