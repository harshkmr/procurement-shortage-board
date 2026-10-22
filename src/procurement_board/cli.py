"""Command-line interface for the Procurement Shortage Board."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from procurement_board.calculator import compute_shortages
from procurement_board.exceptions import (
    FixtureLoadError,
    LockfileIntegrityError,
    LockfileViolation,
    ProcurementBoardError,
    RendererError,
)
from procurement_board.loader import load_all_fixtures
from procurement_board.lockfile import (
    enforce_strict_compliance,
    validate_lockfile_compliance,
)
from procurement_board.renderer import render_shortage_board_image
from procurement_board.summary import build_replenishment_summary, export_summary_json


def create_parser() -> argparse.ArgumentParser:
    """Create command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="procurement-board",
        description="Deterministic procurement shortage board with ImageMagick PNG contact sheet rendering.",
    )
    parser.add_argument(
        "--erp-dir",
        default="fixtures/erp",
        help="Path to directory containing ERP fixture exports (inventory, bom, demand, purchase_orders).",
    )
    parser.add_argument(
        "--lockfile",
        default="fixtures/supply_dependencies.lock",
        help="Path to supply_dependencies.lock file.",
    )
    parser.add_argument(
        "--output-summary",
        default="replenishment_summary.json",
        help="Path to write the machine-readable replenishment summary JSON.",
    )
    parser.add_argument(
        "--output-image",
        default="shortage_board.png",
        help="Path to write the ImageMagick PNG shortage contact sheet.",
    )
    parser.add_argument(
        "--risk-threshold",
        default="HIGH",
        choices=["CRITICAL", "HIGH", "MEDIUM", "LOW", "ALL"],
        help="Minimum risk tier of items to display on the PNG contact sheet (default: HIGH).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 immediately if any lockfile violations are detected.",
    )
    parser.add_argument(
        "--timestamp",
        default=None,
        help="Override generation timestamp for deterministic/reproducible runs (e.g. 2024-11-01T00:00:00Z).",
    )
    parser.add_argument(
        "--magick-path",
        default=None,
        help="Explicit path to ImageMagick 'magick' executable.",
    )
    parser.add_argument(
        "--engine",
        default="auto",
        choices=["auto", "imagemagick", "pillow"],
        help="Rendering engine to use for contact sheet (default: auto).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose output.",
    )
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    """Execute the procurement shortage board CLI.

    Args:
        argv: Command-line arguments. Defaults to sys.argv[1:].

    Returns:
        Exit code: 0 on success, 1 on strict lockfile violation, 2 on load/runtime error.
    """
    parser = create_parser()
    args = parser.parse_args(argv)

    try:
        # 1. Load Fixtures
        if args.verbose:
            print(f"[INFO] Loading ERP fixtures from '{args.erp_dir}' and lockfile '{args.lockfile}'...")
        inventory, boms, demand, pos, lockfile = load_all_fixtures(args.erp_dir, args.lockfile)

        # 2. Lockfile Compliance Validation
        if args.verbose:
            print("[INFO] Validating supply_dependencies.lock compliance...")
        violations = validate_lockfile_compliance(
            lockfile=lockfile,
            boms=boms,
            purchase_orders=pos,
        )

        if violations and args.strict:
            print(f"[ERROR] Strict lockfile enforcement failed: {len(violations)} violation(s) found.", file=sys.stderr)
            for v in violations:
                print(f"  - [{v.violation_type.value}] SKU '{v.sku}': {v.details}", file=sys.stderr)
            return 1

        # 3. Compute Shortages
        if args.verbose:
            print("[INFO] Computing component shortages and risk scoring...")
        items = compute_shortages(
            inventory=inventory,
            boms=boms,
            demand_orders=demand,
            purchase_orders=pos,
            lockfile=lockfile,
        )

        # 4. Generate & Export Replenishment Summary JSON
        if args.verbose:
            print(f"[INFO] Building replenishment summary -> '{args.output_summary}'...")
        summary = build_replenishment_summary(
            items=items,
            violations=violations,
            lockfile=lockfile,
            timestamp=args.timestamp,
        )
        export_summary_json(summary, args.output_summary)

        # 5. Render PNG Contact Sheet
        if args.verbose:
            print(f"[INFO] Rendering visual shortage board -> '{args.output_image}'...")
        render_shortage_board_image(
            items=items,
            output_path=args.output_image,
            lockfile_checksum=lockfile.checksum,
            timestamp=summary.generated_at,
            risk_threshold=args.risk_threshold,
            magick_path=args.magick_path,
            engine=args.engine,
        )

        # Summary printout
        print("=== Procurement Shortage Board ===")
        print(f"Total SKUs Analyzed : {summary.total_skus_analyzed}")
        print(f"Shorted SKUs        : {summary.shorted_skus}")
        print(f"Critical Risk Items : {summary.critical_items_count}")
        print(f"High Risk Items     : {summary.high_items_count}")
        print(f"Total Exposure Cost : ${summary.total_replenishment_cost:,.2f}")
        print(f"Lockfile Status     : {summary.lockfile_status}")
        if violations:
            print(f"Lockfile Violations : {len(violations)} (run with --strict to block)")
        print(f"Summary JSON Output : {args.output_summary}")
        print(f"Shortage Board PNG  : {args.output_image}")
        print("==================================")

        return 0

    except (FixtureLoadError, LockfileIntegrityError) as err:
        print(f"[ERROR] Fixture loading failed: {err}", file=sys.stderr)
        return 2
    except LockfileViolation as err:
        print(f"[ERROR] Lockfile violation: {err}", file=sys.stderr)
        return 1
    except (RendererError, ProcurementBoardError) as err:
        print(f"[ERROR] Board processing failed: {err}", file=sys.stderr)
        return 2
    except Exception as err:
        print(f"[ERROR] Unexpected fatal error: {err}", file=sys.stderr)
        return 2


def main() -> None:
    """CLI entry point."""
    sys.exit(run())


if __name__ == "__main__":
    main()
