"""Interactive demonstration script for ImageMagick Procurement Shortage Board."""

from __future__ import annotations

import json
from pathlib import Path

from procurement_board.calculator import compute_shortages
from procurement_board.loader import load_all_fixtures, load_lockfile, load_purchase_orders
from procurement_board.lockfile import validate_lockfile_compliance
from procurement_board.png_metadata import extract_png_metadata
from procurement_board.renderer import render_shortage_board_image
from procurement_board.summary import build_replenishment_summary, export_summary_json


def main() -> None:
    print("=" * 80)
    print("  IMAGE-MAGICK PROCUREMENT SHORTAGE BOARD - INTERACTIVE DEMO")
    print("=" * 80)

    # 1. Load Fixtures
    print("\n[Step 1] Loading ERP Fixture Exports & Lockfile...")
    erp_dir = Path("fixtures/erp")
    lockfile_path = Path("fixtures/supply_dependencies.lock")

    inv, boms, demand, pos, lockfile = load_all_fixtures(erp_dir, lockfile_path)
    print(f"  [OK] Inventory records loaded : {len(inv)} SKUs")
    print(f"  [OK] BOM assemblies loaded    : {len(boms)} assemblies")
    print(f"  [OK] Demand orders loaded     : {len(demand)} production orders")
    print(f"  [OK] Open POs loaded          : {len(pos)} inbound shipments")
    print(f"  [OK] Lockfile checksum        : {lockfile.checksum[:24]}...")

    # 2. Lockfile Compliance
    print("\n[Step 2] Auditing Supply Chain Compliance against supply_dependencies.lock...")
    violations = validate_lockfile_compliance(lockfile, boms=boms, purchase_orders=pos)
    if not violations:
        print("  [OK] Lockfile Status: 100% COMPLIANT (All suppliers and revisions verified)")
    else:
        print(f"  [WARN] Violations detected: {len(violations)}")

    # 3. Compute Shortages
    print("\n[Step 3] Computing Net Component Shortages, MOQ Batching & Risk Scoring...")
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    # Print Formatted Table
    print("\n" + "-" * 115)
    print(
        f"{'SKU':<10} | {'Demand':>7} | {'Avail':>7} | {'PO Qty':>7} | {'Shortage':>8} | "
        f"{'Reorder':>8} | {'MOQ':>6} | {'Cost/ea':>7} | {'Ext. Cost':>10} | {'Tier':<8} | {'Score':>5}"
    )
    print("-" * 115)

    for it in items:
        tier_label = it.risk_tier.name
        print(
            f"{it.sku:<10} | {it.gross_demand:>7,} | {it.on_hand_available:>7,} | {it.inbound_po_qty:>7,} | "
            f"{it.net_shortage:>8,} | {it.replenishment_qty:>8,} | {it.moq:>6,} | "
            f"${it.unit_cost:>6.2f} | ${it.total_cost:>9.2f} | {tier_label:<8} | {it.risk_score:>5.1f}"
        )
    print("-" * 115)

    # 4. Summary Export
    print("\n[Step 4] Exporting Machine-Readable Replenishment Summary JSON...")
    summary = build_replenishment_summary(
        items=items,
        violations=violations,
        lockfile=lockfile,
        timestamp="2024-11-01T00:00:00Z",
    )
    summary_path = Path("replenishment_summary.json")
    export_summary_json(summary, summary_path)
    print(f"  [OK] Saved: {summary_path.resolve()} ({summary_path.stat().st_size:,} bytes)")
    print(f"    - Total Shorted SKUs   : {summary.shorted_skus} of {summary.total_skus_analyzed}")
    print(f"    - Critical Risk SKUs   : {summary.critical_items_count}")
    print(f"    - High Risk SKUs       : {summary.high_items_count}")
    print(f"    - Total Financial Cost : ${summary.total_replenishment_cost:,.2f}")

    # 5. Render Visual Contact Sheet
    print("\n[Step 5] Rendering ImageMagick Visual PNG Contact Sheet...")
    board_path = Path("shortage_board.png")
    render_shortage_board_image(
        items=items,
        output_path=board_path,
        lockfile_checksum=lockfile.checksum,
        timestamp=summary.generated_at,
        risk_threshold="HIGH",
    )
    print(f"  [OK] Saved: {board_path.resolve()} ({board_path.stat().st_size:,} bytes)")

    # 6. Extract Embedded PNG Metadata
    print("\n[Step 6] Verifying Embedded RFC-2083 PNG Text Metadata Chunks...")
    meta = extract_png_metadata(board_path)
    for k, v in meta.items():
        print(f"    [{k:<24}] = {v}")

    # 7. Demonstrate Lockfile Strict Enforcement
    print("\n[Step 7] Testing Lockfile Violation Detection (Negative Test Scenario)...")
    bad_pos = load_purchase_orders("fixtures/bad_fixtures/unknown_supplier.json")
    bad_violations = validate_lockfile_compliance(lockfile, purchase_orders=bad_pos)
    print(f"  [OK] Caught {len(bad_violations)} unauthorized supplier violation:")
    for v in bad_violations:
        print(f"    - SKU '{v.sku}': Expected supplier '{v.expected}', but got '{v.actual}'")

    print("\n" + "=" * 80)
    print("  ALL DEMO STEPS COMPLETED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    main()
