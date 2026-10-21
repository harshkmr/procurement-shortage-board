"""Golden regression tests for end-to-end shortage calculation and determinism."""

from __future__ import annotations

import json
from pathlib import Path

from procurement_board.calculator import compute_shortages
from procurement_board.loader import load_all_fixtures
from procurement_board.png_metadata import extract_png_metadata
from procurement_board.renderer import render_shortage_board_image
from procurement_board.summary import build_replenishment_summary, summary_to_dict

GOLDEN_TIMESTAMP = "2024-11-01T00:00:00Z"


def test_golden_shortage_metrics(erp_dir: Path, lockfile_path: Path):
    """Test full pipeline matches golden numerical expectations."""
    inv, boms, demand, pos, lockfile = load_all_fixtures(erp_dir, lockfile_path)
    items = compute_shortages(inv, boms, demand, pos, lockfile)
    summary = build_replenishment_summary(items, (), lockfile, timestamp=GOLDEN_TIMESTAMP)
    data = summary_to_dict(summary)

    # Validate high-level golden metrics
    metrics = data["metrics"]
    assert metrics["total_skus_analyzed"] == 12
    assert metrics["shorted_skus"] == 8
    assert metrics["critical_items_count"] == 5
    assert metrics["high_items_count"] == 3
    assert metrics["total_replenishment_cost"] == 29142.50

    # Validate specific golden components
    items_by_sku = {it.sku: it for it in items}

    # MCU-3201: demand 2150, avail 900, PO 500 => shortage 750, reorder 750, $9375.00
    mcu = items_by_sku["MCU-3201"]
    assert mcu.gross_demand == 2150
    assert mcu.net_shortage == 750
    assert mcu.replenishment_qty == 750
    assert mcu.total_cost == 9375.00

    # SENS-7701: demand 2200, avail 100, PO 800 => shortage 1300, reorder 1300 (MOQ 50), $11570.00
    sens = items_by_sku["SENS-7701"]
    assert sens.gross_demand == 2200
    assert sens.net_shortage == 1300
    assert sens.replenishment_qty == 1300
    assert sens.total_cost == 11570.00

    # CON-3310: demand 800, avail 580, PO 200 => shortage 20, MOQ 100 => reorder 100, $110.00
    con = items_by_sku["CON-3310"]
    assert con.net_shortage == 20
    assert con.replenishment_qty == 100
    assert con.total_cost == 110.00

    # Covered items
    for covered in ["CAP-1002", "RES-4410", "BRK-5503", "FAS-8812"]:
        assert items_by_sku[covered].net_shortage == 0
        assert items_by_sku[covered].replenishment_qty == 0
        assert items_by_sku[covered].total_cost == 0.0


def test_golden_image_metadata(tmp_path: Path, erp_dir: Path, lockfile_path: Path):
    """Test rendered image embeds golden metadata tags."""
    inv, boms, demand, pos, lockfile = load_all_fixtures(erp_dir, lockfile_path)
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    golden_png = tmp_path / "golden_board.png"
    render_shortage_board_image(
        items=items,
        output_path=golden_png,
        lockfile_checksum=lockfile.checksum,
        timestamp=GOLDEN_TIMESTAMP,
        risk_threshold="HIGH",
    )

    meta = extract_png_metadata(golden_png)
    assert meta["Title"] == "Procurement Shortage Board"
    assert meta["Generated-At"] == GOLDEN_TIMESTAMP
    assert meta["Lockfile-Checksum"] == lockfile.checksum
    assert meta["Total-Shortage-Items"] == "8"
    assert meta["High-Risk-Count"] == "8"  # 5 CRITICAL + 3 HIGH meet HIGH threshold
