# Procurement Shortage Board

A deterministic procurement shortage board in Python that ingests ERP fixture exports, enforces supplier and revision locks from `supply_dependencies.lock`, computes component-level net shortages and risk tiers with MOQ batching, emits a machine-readable replenishment summary JSON, and renders an industrial visual contact sheet PNG via ImageMagick with embedded RFC-2083 metadata.

---

## Overview

In hardware and electronics manufacturing, assembling complex products requires dozens of physical components. This tool provides deterministic shortage tracking and lockfile enforcement:

1. **Ingests ERP Fixture Exports** (JSON) containing inventory records (`inventory.json`), Bills of Materials (`bom.json`), production schedules (`demand.json`), and open purchase orders (`purchase_orders.json`).
2. **Enforces `supply_dependencies.lock`** — validates that all components are authorized, supplier IDs match contracted vendors, component revisions match engineering locks, and the lockfile SHA-256 checksum is valid.
3. **Computes Net Shortages & MOQ Batching** — aggregates multi-assembly demand, deducts available stock (accounting for reserved quantities) and inbound PO shipments, and rounds order quantities to supplier Minimum Order Quantities (MOQ).
4. **Assesses Composite Risk Tiers** — scores shortages on a 0–100 scale combining shortage severity, supplier lead times, and production order priority into tiers: `CRITICAL`, `HIGH`, `MEDIUM`, and `LOW`.
5. **Emits Machine-Readable Replenishment Summary** — exports a sorted, deterministic JSON file suitable for purchasing systems and automated procurement pipelines.
6. **Renders Visual Contact Sheet PNG** — uses ImageMagick (`magick`) to composite high-risk shortages into a dark-themed visual board with color-coded severity badges, with a built-in Pillow engine for 100% offline environments.
7. **Embeds PNG Chunk Metadata** — injects RFC-2083 text chunks (`tEXt`) directly into the PNG image containing audit tags (checksum, risk counts, exposure, timestamp).

All processing is **100% offline** with zero network requirements.

---

## Quick Start

### Prerequisites

- **Python 3.12+**
- *(Optional)* **ImageMagick 7+** on `PATH` (or specified via `--magick-path`). If ImageMagick is not installed, the built-in Pillow engine automatically renders the contact sheet.

### Installation

```bash
cd "Procurement shortage board"
pip install -e ".[dev]"
```

### Quick Run

```bash
# Run the interactive demonstration script
python demo.py

# Or run the CLI directly
python -m procurement_board
```

---

## CLI Usage

```
procurement-board [OPTIONS]
```

### Flags

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--erp-dir` | `PATH` | `fixtures/erp` | Directory containing ERP fixture exports (`inventory.json`, `bom.json`, `demand.json`, `purchase_orders.json`). |
| `--lockfile` | `PATH` | `fixtures/supply_dependencies.lock` | Path to locked supplier dependency file. Verified with SHA-256 checksum on load. |
| `--output-summary` | `PATH` | `replenishment_summary.json` | Path for the machine-readable JSON replenishment summary output. |
| `--output-image` | `PATH` | `shortage_board.png` | Path for the rendered PNG contact sheet. |
| `--risk-threshold` | `CHOICE` | `HIGH` | Minimum risk tier to display on the contact sheet: `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `ALL`. |
| `--strict` | `FLAG` | `False` | When set, exits with code 1 if any lockfile violations (unapproved supplier, revision mismatch, unregistered SKU) are detected. |
| `--timestamp` | `TEXT` | *current UTC* | ISO-8601 timestamp string for deterministic golden-file verification in CI. |
| `--magick-path` | `PATH` | `None` | Explicit path to the ImageMagick `magick` executable. |
| `--engine` | `CHOICE` | `auto` | Rendering engine to use: `auto` (ImageMagick if available, else Pillow), `imagemagick`, or `pillow`. |
| `-v`, `--verbose` | `FLAG` | `False` | Enable detailed progress logging. |

### Exit Codes

- `0`: Success (all calculations, summary, and image generated; in strict mode, zero violations).
- `1`: Strict violation (one or more lockfile violations detected when running with `--strict`).
- `2`: Load or runtime failure (missing fixtures, corrupt JSON, invalid argument).

### Examples

```bash
# Standard execution with defaults
python -m procurement_board

# Filter contact sheet to only CRITICAL risk items
python -m procurement_board --risk-threshold CRITICAL --output-image critical_board.png

# Strict mode for CI/CD gates (fails if unauthorized suppliers or revision drift exist)
python -m procurement_board --strict

# Deterministic golden run with explicit timestamp
python -m procurement_board --timestamp "2024-11-01T00:00:00Z" -v

# Force ImageMagick rendering engine with custom binary path
python -m procurement_board --engine imagemagick --magick-path "C:\Program Files\ImageMagick\magick.exe"
```

---

## Architecture

```
src/procurement_board/
├── __init__.py          # Public API exports and package version (__version__ = "1.0.0")
├── __main__.py          # python -m procurement_board entry point
├── cli.py               # Argument parsing, CLI orchestration, and exit code handling
├── models.py            # Frozen dataclasses (InventoryItem, BOMEntry, ShortageItem, etc.) and RiskTier enum
├── exceptions.py        # Domain exceptions (FixtureLoadError, LockfileViolation, RendererError, etc.)
├── loader.py            # JSON fixture loader, schema validation, and SHA-256 lockfile verification
├── lockfile.py          # Lockfile compliance auditor (unregistered SKUs, supplier/revision mismatches)
├── calculator.py        # Shortage math, gross demand aggregation, MOQ batching, and risk scoring
├── summary.py           # Machine-readable JSON summary builder and exporter
├── png_metadata.py      # Pure-Python RFC-2083 PNG chunk reader/writer and metadata injector
└── renderer.py          # Visual contact sheet generator (ImageMagick CLI + Pillow fallback)
```

---

## How Shortage Math & Risk Scoring Work

For each component SKU, the calculation engine computes:

### 1. Gross Demand
Aggregated across all production demand orders and their Bills of Materials:
$$\text{GrossDemand}(sku) = \sum_{d \in \text{Demand}} d.\text{quantity} \times \text{BOM}(d.\text{assembly\_id}, sku).\text{quantity\_per}$$

### 2. Available Supply
Accounts for reserved stock allocated to active work-in-progress, floored at zero:
$$\text{AvailableStock}(sku) = \max(0, \text{on\_hand} - \text{reserved}) + \sum_{p \in \text{InboundPOs}(sku)} p.\text{quantity}$$

### 3. Net Shortage
$$\text{NetShortage}(sku) = \max(0, \text{GrossDemand}(sku) - \text{AvailableStock}(sku))$$

### 4. MOQ Batch Replenishment
Orders are rounded up to the supplier's contracted Minimum Order Quantity:
$$\text{ReplenishmentQty}(sku) = \begin{cases} 0 & \text{if } \text{NetShortage} = 0 \\ \lceil \frac{\text{NetShortage}}{\text{moq}} \rceil \times \text{moq} & \text{if } \text{moq} > 0 \\ \text{NetShortage} & \text{otherwise} \end{cases}$$

### 5. Extended Cost Exposure
$$\text{TotalCost}(sku) = \text{round}(\text{ReplenishmentQty}(sku) \times \text{unit\_cost}, 2)$$

### 6. Composite Risk Score (0–100 Points)
The risk score evaluates operational severity without arbitrary heuristics:
- **Shortage Severity (0–40 pts)**: $(\text{NetShortage} / \text{GrossDemand}) \times 40.0$
- **Lead Time Factor (0–30 pts)**: $\min(30.0, (\text{lead\_time\_days} / 35.0) \times 30.0)$
- **Production Urgency (0–30 pts)**: $30.0$ if needed for an `urgent` assembly order, $18.0$ for `standard`, $8.0$ for `low`.

**Risk Tier Classification:**
- `CRITICAL`: Risk score $\ge 60.0$, OR net shortage $> 0$ with `urgent` priority and lead time $\ge 21$ days.
- `HIGH`: Risk score $\ge 40.0$, OR net shortage $> 0$ with lead time $\ge 14$ days.
- `MEDIUM`: Net shortage $> 0$.
- `LOW`: Net shortage $= 0$ (inventory fully covers demand).

---

## How the Lockfile Works

The `supply_dependencies.lock` file is the procurement equivalent of `poetry.lock` or `package-lock.json` in software:

```json
{
  "lockfile_version": "1.0",
  "generated_at": "2024-11-01T00:00:00Z",
  "checksum": "sha256:89ee2a258e24ec8a76c4b2cf15122b9803f382e3c9496712e38f6e6c217664c7",
  "entries": {
    "MCU-3201": {
      "supplier_id": "SUP-001",
      "supplier_name": "Apex Semiconductors",
      "locked_revision": "rev-B",
      "unit_cost": 12.50,
      "lead_time_days": 21,
      "moq": 250,
      "currency": "USD"
    }
  }
}
```

- **Enforcement**: Checks that any required part exists in the lockfile, purchases only route to the locked supplier ID, and only authorized component revisions are used.
- **Integrity**: `loader.py` verifies the SHA-256 checksum of the canonical entries on load, immediately detecting any accidental tampering or corruption.

---

## How ImageMagick Rendering Works

The renderer creates a visual contact sheet (`shortage_board.png`):
1. **Engine Selection**: If ImageMagick (`magick`) is detected on the system or specified via `--magick-path`, the renderer executes `magick` CLI commands to composite the canvas, tiles, typography, and badges. If ImageMagick is absent (e.g., in a minimal CI container), the built-in Pillow engine produces an identical layout.
2. **Contact Sheet Layout**: Cards are laid out in a responsive 3-column grid sorted primary by risk score descending, secondary by net shortage descending, and tertiary by SKU alphabetically.
3. **Audit Chunk Injection**: Standard RFC-2083 `tEXt` chunks are injected into the PNG before the `IEND` marker, embedding `Title`, `Generated-At`, `Lockfile-Checksum`, `Total-Shortage-Items`, `High-Risk-Count`, and `Total-Replenishment-Cost`.

---

## Testing

```bash
# Run the full test suite
python -m pytest tests/ -v

# Run with test coverage report
python -m pytest tests/ -v --cov=src/procurement_board --cov-report=term-missing
```

All 55+ tests run 100% offline without network access or external binary prerequisites.
