"""
Root conftest for all gate tests.
Converts any skipped test into a failure — gate tests must never be skipped.
"""
import pytest


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    result = yield
    report = result.get_result()
    if report.skipped:
        report.outcome = "failed"
        reason = ""
        if hasattr(report.longrepr, "reprcrash"):
            reason = getattr(report.longrepr.reprcrash, "message", "")
        elif isinstance(report.longrepr, tuple) and len(report.longrepr) >= 3:
            reason = str(report.longrepr[2])
        report.longrepr = f"GATE FAIL: test was skipped (skips are not allowed in gate tests). Reason: {reason}"
