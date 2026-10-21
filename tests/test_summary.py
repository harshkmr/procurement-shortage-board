"""Unit tests for replenishment summary building, formatting, and JSON export."""

from __future__ import annotations

import json
from pathlib import Path

from procurement_board.calculator import compute_shortages
from procurement_board.loader import load_all_fixtures
from procurement_board.models import LockViolationRecord, RiskTier, ViolationType
from procurement_board.summary import (
    build_replenishment_summary,
    export_summary_json,
    summary_to_dict,
)


def test_build_replenishment_summary_metrics(sample_dataset):
    """Test metrics calculated in replenishment summary."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    summary = build_replenishment_summary(
        items=items,
        violations=(),
        lockfile=lockfile,
        timestamp="2024-11-01T12:00:00Z",
    )

    assert summary.generated_at == "2024-11-01T12:00:00Z"
    assert summary.total_skus_analyzed == 12
    assert summary.shorted_skus == 8
    assert summary.critical_items_count == 5
    assert summary.high_items_count == 3
    assert summary.lockfile_status == "COMPLIANT"
    assert summary.total_replenishment_cost > 0.0
    assert summary.lockfile_checksum == lockfile.checksum


def test_summary_determinism(sample_dataset):
    """Test that summary generation is 100% deterministic with identical inputs."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items1 = compute_shortages(inv, boms, demand, pos, lockfile)
    items2 = compute_shortages(inv, boms, demand, pos, lockfile)

    ts = "2024-11-01T00:00:00Z"
    summary1 = build_replenishment_summary(items1, (), lockfile, timestamp=ts)
    summary2 = build_replenishment_summary(items2, (), lockfile, timestamp=ts)

    dict1 = summary_to_dict(summary1)
    dict2 = summary_to_dict(summary2)

    assert dict1 == dict2

    json1 = json.dumps(dict1, indent=2, sort_keys=True)
    json2 = json.dumps(dict2, indent=2, sort_keys=True)

    assert json1 == json2


def test_export_summary_json(tmp_path: Path, sample_dataset):
    """Test exporting summary to file and reading back valid JSON."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)
    summary = build_replenishment_summary(items, (), lockfile, timestamp="2024-11-01T00:00:00Z")

    out_file = tmp_path / "export_summary.json"
    raw_str = export_summary_json(summary, out_file)

    assert out_file.is_file()
    assert out_file.stat().st_size > 0

    with open(out_file, "r", encoding="utf-8") as f:
        loaded = json.load(f)

    assert loaded["metadata"]["lockfile_status"] == "COMPLIANT"
    assert loaded["metrics"]["total_skus_analyzed"] == 12
    assert len(loaded["replenishment_items"]) == 12


def test_summary_with_violations(sample_dataset):
    """Test summary reports VIOLATIONS_DETECTED when violations are present."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    violation = LockViolationRecord(
        sku="TEST-SKU",
        violation_type=ViolationType.UNAPPROVED_SUPPLIER,
        expected="SUP-1",
        actual="SUP-2",
        details="Unauthorized supplier test",
    )

    summary = build_replenishment_summary(items, (violation,), lockfile, timestamp="2024-11-01T00:00:00Z")
    data = summary_to_dict(summary)

    assert data["metadata"]["lockfile_status"] == "VIOLATIONS_DETECTED"
    assert data["metadata"]["violation_count"] == 1
    assert len(data["violations"]) == 1
    assert data["violations"][0]["sku"] == "TEST-SKU"
