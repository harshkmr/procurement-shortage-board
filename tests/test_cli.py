"""End-to-end integration tests for the CLI entry point."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from procurement_board.cli import run


def test_cli_help(capsys):
    """Test CLI --help displays usage and exits 0."""
    with pytest.raises(SystemExit) as exc:
        run(["--help"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert "procurement-board" in captured.out
    assert "--erp-dir" in captured.out
    assert "--lockfile" in captured.out


def test_cli_success(tmp_path: Path, erp_dir: Path, lockfile_path: Path, capsys):
    """Test successful CLI execution with custom outputs."""
    summary_path = tmp_path / "replenishment_summary.json"
    image_path = tmp_path / "shortage_board.png"

    exit_code = run(
        [
            "--erp-dir",
            str(erp_dir),
            "--lockfile",
            str(lockfile_path),
            "--output-summary",
            str(summary_path),
            "--output-image",
            str(image_path),
            "--timestamp",
            "2024-11-01T12:00:00Z",
            "-v",
        ]
    )

    assert exit_code == 0
    assert summary_path.is_file()
    assert image_path.is_file()

    # Verify summary contents
    with open(summary_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["metadata"]["lockfile_status"] == "COMPLIANT"
    assert data["metrics"]["total_skus_analyzed"] == 12

    captured = capsys.readouterr()
    assert "Procurement Shortage Board" in captured.out
    assert "Total SKUs Analyzed : 12" in captured.out


def test_cli_strict_violation_failure(tmp_path: Path, bad_fixtures_dir: Path, capsys):
    """Test --strict flag exits with code 1 when lockfile violations exist."""
    # Create temporary ERP directory using wrong revision PO
    erp_bad = tmp_path / "erp_bad"
    erp_bad.mkdir()

    fixtures_orig = Path("fixtures/erp")
    for f in ["inventory.json", "bom.json", "demand.json"]:
        (erp_bad / f).write_text((fixtures_orig / f).read_text(encoding="utf-8"), encoding="utf-8")

    # Use wrong_revision_po as purchase_orders.json
    (erp_bad / "purchase_orders.json").write_text(
        (bad_fixtures_dir / "wrong_revision_po.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    exit_code = run(
        [
            "--erp-dir",
            str(erp_bad),
            "--lockfile",
            "fixtures/supply_dependencies.lock",
            "--strict",
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert "Strict lockfile enforcement failed" in captured.err


def test_cli_missing_fixtures_exit_2(tmp_path: Path, capsys):
    """Test non-existent fixture directory exits with code 2."""
    exit_code = run(
        [
            "--erp-dir",
            str(tmp_path / "nonexistent_dir"),
        ]
    )
    assert exit_code == 2
    captured = capsys.readouterr()
    assert "Fixture loading failed" in captured.err
