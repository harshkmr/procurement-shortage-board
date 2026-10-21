# Procurement Shortage Board

A deterministic procurement shortage board that ingests ERP data (CSV), computes part-level shortages and risk tiers, and renders a visual contact-sheet summary using ImageMagick.

---

## Overview

This tool helps procurement teams identify and prioritize material shortages. It:

1. **Parses ERP export files** (CSV) containing inventory, demand, supplier, and pricing data.
2. **Computes shortages** — how many units each part is short, the dollar exposure, and a risk tier.
3. **Generates a JSON summary** with all shortage details, suitable for dashboards or downstream tooling.
4. **Renders a PNG contact sheet** via ImageMagick (`magick`), giving a single at-a-glance visual board of all shortages sorted by severity.
5. **Supports a lockfile** to pin results for reproducibility and change detection.

All processing is **fully offline** — no network access required.

---

## Quick Start

### Prerequisites

- **Python 3.12+**
- **ImageMagick 7+** installed and available on `PATH` (or specify `--magick-path`)

### Installation

```bash
# Clone and install in editable mode with dev dependencies
cd "Procurement shortage board"
pip install -e ".[dev]"
```

### First Run

```bash
# Generate the shortage board from ERP data
procurement-board --erp-dir fixtures/erp/ --output-summary output/summary.json --output-image output/board.png
```

---

## CLI Usage

```
procurement-board [OPTIONS]
```

### Flags

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--erp-dir` | `PATH` | `fixtures/erp/` | Directory containing ERP CSV export files. |
| `--lockfile` | `PATH` | `None` | Path to a lockfile for pinning/validating results. If the file exists, results are validated against it. If absent, a new lockfile is written. |
| `--output-summary` | `PATH` | `replenishment_summary.json` | Path for the JSON shortage summary output. |
| `--output-image` | `PATH` | `shortage_board.png` | Path for the rendered PNG contact sheet. |
| `--risk-threshold` | `TEXT` | `LOW` | Minimum risk tier to include. One of: `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`. |
| `--strict` | `FLAG` | `False` | When set, exit with code 2 if any CRITICAL shortages are found. |
| `--timestamp` | `TEXT` | *now* | ISO-8601 timestamp to stamp on the report. Ensures deterministic output in CI. |
| `--magick-path` | `PATH` | `magick` | Path to the ImageMagick `magick` binary. |

### Examples

```bash
# Basic run with defaults
procurement-board

# Custom ERP directory and strict mode
procurement-board --erp-dir data/exports/ --strict

# Pin results with a lockfile and a fixed timestamp for CI
procurement-board --lockfile board.lock --timestamp 2025-01-15T12:00:00

# Only show HIGH and CRITICAL shortages
procurement-board --risk-threshold HIGH

# Use a specific ImageMagick binary
procurement-board --magick-path /usr/local/bin/magick
```

---

## Architecture

```
src/procurement_board/
├── __init__.py          # Package metadata (__version__)
├── __main__.py          # python -m procurement_board entry point
├── cli.py               # Argument parsing & orchestration
├── models.py            # Frozen dataclasses (Part, Shortage, BoardResult, etc.)
├── enums.py             # RiskTier enum
├── parser.py            # CSV ingestion — reads ERP exports into domain models
├── engine.py            # Shortage computation & risk assessment
├── lockfile.py          # Lockfile generation & validation
├── renderer.py          # ImageMagick contact-sheet rendering (subprocess)
└── summary.py           # JSON summary serialization
```

### Data Flow

```
ERP CSVs → parser → [Part] → engine → [Shortage] → summary → JSON
                                                   → renderer → PNG
                                                   → lockfile → .lock
```

---

## How Shortage Math Works

For each part, the engine computes:

### Shortage Quantity

```
shortage_qty = max(0, demand_qty - on_hand_qty)
```

### Shortage Percentage

```
shortage_pct = (shortage_qty / demand_qty) * 100    # when demand_qty > 0
shortage_pct = 0.00                                  # when demand_qty == 0
```

### Dollar Exposure

```
dollar_exposure = shortage_qty × unit_price
```

All currency values are rounded to **2 decimal places**.

### Risk Tier Assignment

| Condition | Tier |
|-----------|------|
| `shortage_pct >= 80` OR `lead_time_days >= 90` | **CRITICAL** |
| `shortage_pct >= 50` OR `lead_time_days >= 60` | **HIGH** |
| `shortage_pct >= 20` OR `lead_time_days >= 30` | **MEDIUM** |
| Otherwise | **LOW** |

Tiers are evaluated top-to-bottom; the first matching rule wins.

---

## How the Lockfile Works

The lockfile captures a deterministic snapshot of the computed shortages so that results can be validated across runs.

1. **First run** (no lockfile exists): The engine computes shortages and writes the lockfile as a sorted JSON object containing part numbers, shortage quantities, risk tiers, and a SHA-256 content hash.
2. **Subsequent runs** (lockfile exists): The engine computes shortages, then compares them against the lockfile. If the results differ, the CLI exits with a non-zero code and reports the drift.
3. **Updating**: Delete the lockfile and re-run to generate a fresh one.

The lockfile is deterministic — same inputs always produce the same lockfile byte-for-byte.

---

## How ImageMagick Rendering Works

The renderer calls ImageMagick's `magick` CLI to produce a PNG contact sheet:

1. **Individual cards** are generated as labeled color-coded rectangles (one per shortage). Card background color reflects the risk tier (red = CRITICAL, orange = HIGH, yellow = MEDIUM, green = LOW).
2. **Cards are composited** into a grid layout, sorted by risk tier (most severe first), then by part number alphabetically.
3. **A header** with the report title, timestamp, and summary statistics is prepended.
4. The final image is written to the `--output-image` path.

All ImageMagick commands are built deterministically — same shortages and timestamp always produce the same command sequence. The renderer calls `magick` via `subprocess.run()` and raises on non-zero exit codes.

---

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run with coverage
python -m pytest tests/ -v --cov=procurement_board --cov-report=term-missing

# Run a specific test file
python -m pytest tests/test_engine.py -v
```

Tests use fixtures from `fixtures/erp/` and `fixtures/bad_fixtures/`. All tests are deterministic, offline, and fast.

---

## License

Internal project — not for external distribution.
