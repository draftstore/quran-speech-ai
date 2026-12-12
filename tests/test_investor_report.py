"""Unit tests for the investor 3-tier executive report generator."""

from __future__ import annotations

from pathlib import Path

from scripts.generate_investor_report import (
    DEFAULT_INPUT,
    generate_report,
    load_and_validate_telemetry,
)


def test_canonical_telemetry_schema_valid() -> None:
    data = load_and_validate_telemetry(DEFAULT_INPUT)
    assert data["total_ayahs_processed"] == 2256
    assert data["preflight_skipped_files"] == 0
    assert data["tiers"]["tier1_professional_qari"]["passed_target"] is True
    assert data["tiers"]["tier2_learner_with_errors"]["passed_target"] is True
    assert data["tiers"]["tier3_negative_control"]["passed_target"] is True


def test_generate_report_outputs_markdown(tmp_path: Path) -> None:
    out_file = tmp_path / "executive_report.md"
    result_path = generate_report(DEFAULT_INPUT, out_file)
    assert result_path.exists()
    content = result_path.read_text(encoding="utf-8")
    assert "PASS (3/3 GATES VERIFIED)" in content
    assert "93.3%" in content
    assert "74.38%" in content
    assert "11.4%" in content
    assert "IKHFA" in content
