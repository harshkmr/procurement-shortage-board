# Spec — ImageMagick Procurement Shortage Board

> *This spec was synthesized from the implementation plan discussion.*

## Problem Statement

Hardware and electronics manufacturers need a deterministic, auditable system to detect component procurement shortages from ERP fixture exports, enforce approved supplier and revision constraints from a lockfile, and produce both machine-readable replenishment orders and a visual contact sheet of high-risk items for factory managers. No existing tool in this workspace addresses this workflow, and manual spreadsheet tracking is error-prone, non-deterministic, and lacks supplier revision enforcement.

## Solution

A Python CLI (`procurement-board`) that:
1. Ingests ERP fixture JSON files (inventory, BOM, demand, purchase orders).
2. Validates all procurement actions against `supply_dependencies.lock` (approved suppliers, locked revisions, contracted costs/MOQs).
3. Calculates net component shortages with MOQ batch rounding and risk tier classification.
4. Emits a deterministic `replenishment_summary.json` for automated purchasing systems.
5. Uses ImageMagick (via subprocess or Pillow fallback) to render a PNG contact sheet of high-risk shortage items with embedded tEXt metadata chunks.

## User Stories

1. As a procurement analyst, I want to run a single CLI command against ERP exports so that I get a complete shortage report without manual calculation.
2. As a procurement analyst, I want shortage quantities automatically rounded up to supplier MOQ batches so that my purchase orders comply with contractual minimums.
3. As a supply chain manager, I want all replenishment recommendations validated against an approved supplier lockfile so that no unauthorized vendor or untested revision enters the supply chain.
4. As a factory floor manager, I want a visual PNG contact sheet of high-risk shortages so that I can tape it to the production board and see at a glance what is blocking assembly.
5. As a supply chain manager, I want shortage items color-coded by risk tier (CRITICAL in red, HIGH in amber) so that I can triage procurement urgency visually.
6. As a CI/CD pipeline operator, I want a `--strict` flag that exits with code 1 on any lockfile violation so that automated builds fail when procurement constraints are broken.
7. As an auditor, I want PNG metadata (tEXt chunks) embedded in the shortage board image so that I can trace which lockfile checksum and shortage count produced the image without consulting an external database.
8. As a procurement analyst, I want the JSON summary sorted deterministically (by risk score descending, then shortage descending, then SKU ascending) so that diffs between runs are meaningful.
9. As a developer, I want a `--timestamp` flag for reproducible golden-file testing so that the generated_at field does not change between test runs.
10. As a developer, I want all unit tests to run offline without network access or external binary dependencies so that CI works in air-gapped environments.
11. As a procurement analyst, I want a `--risk-threshold` flag to control which items appear on the contact sheet so that I can generate boards focused on only CRITICAL items during a crisis.
12. As a supply chain manager, I want lockfile violation records included in the JSON summary (not just exceptions) so that I can see all violations at once without running the CLI in strict mode.
13. As a procurement analyst, I want the total replenishment cost and exposure metrics computed in the summary so that I can estimate budget impact immediately.
14. As a developer, I want a `--magick-path` flag to point to a custom ImageMagick binary location so that the tool works in environments where magick is not on PATH.
15. As an auditor, I want the lockfile checksum validated on load so that I can detect tampering or corruption before shortage calculations begin.

## Implementation Decisions

- **Language & Runtime**: Python 3.12+ with full type annotations. No third-party runtime dependencies beyond Pillow (standard image generation fallback).
- **Data Models**: Frozen dataclasses for all domain objects. `tuple` over `list` in immutable containers. `RiskTier` enum with comparison operators reflecting severity ordering.
- **Lockfile Format**: JSON with schema version, checksum, and keyed entries by SKU. Each entry locks supplier_id, locked_revision, unit_cost, lead_time_days, moq, and currency.
- **Shortage Math**: Gross demand aggregated across all BOM × demand order combinations. Net shortage = max(0, gross_demand - available - inbound_po). Replenishment = ceil(net_shortage / moq) × moq.
- **Risk Scoring**: Composite score based on shortage percentage (0-40 pts), lead time (0-30 pts), and priority urgency (0-30 pts). Tiers: CRITICAL (≥70), HIGH (≥50), MEDIUM (≥30), LOW (<30).
- **ImageMagick Integration**: Primary path uses `subprocess.run` calling `magick` CLI. Fallback uses Pillow for PNG generation. Both paths inject PNG tEXt metadata chunks via a pure-Python chunk writer.
- **Determinism**: All outputs sorted by deterministic keys. No use of `time.time()`, `random`, or `uuid` in output paths. Timestamps provided via `--timestamp` flag for golden-file reproducibility.
- **CLI Framework**: `argparse` from stdlib (no external dependency).

## Testing Decisions

- Tests verify behavior through public interfaces: CLI exit codes, JSON output structure, PNG metadata extraction, shortage calculation results.
- Tests do NOT mock internal module boundaries — they mock only external system boundaries (filesystem paths, subprocess calls).
- Seams: `calculator.compute_shortages()`, `lockfile.validate()`, `summary.build_summary()`, `renderer.render_board()`, `cli.main()`.
- All test data uses committed fixture files — no generated or randomized test data.
- PNG metadata assertion uses a pure-Python chunk parser — no ImageMagick binary required for test verification.
- Prior art: similar fixture-driven testing pattern used in the `supplier_award` project at `C:\supplier award planning`.

## Out of Scope

- Real-time ERP API integration (this tool reads static fixture exports only).
- Multi-currency conversion or FX rate fetching.
- Web UI or dashboard server.
- Automatic PO submission to supplier systems.
- Historical trend analysis or time-series forecasting.
- PDF report generation.

## Further Notes

- ImageMagick is not currently installed on this machine. The renderer will use Pillow as the primary rendering engine with ImageMagick as an optional enhancement when available via `--magick-path`.
- The `supply_dependencies.lock` format is inspired by software lockfiles (package-lock.json, poetry.lock) but adapted for hardware procurement with fields like `moq`, `lead_time_days`, and `locked_revision`.
