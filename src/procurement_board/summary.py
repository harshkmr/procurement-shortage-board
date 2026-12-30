"""Machine-readable replenishment summary builder and JSON exporter."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from procurement_board.models import (
    LockViolationRecord,
    Lockfile,
    ReplenishmentSummary,
    RiskTier,
    ShortageItem,
)


def build_replenishment_summary(
    items: tuple[ShortageItem, ...],
    violations: tuple[LockViolationRecord, ...],
    lockfile: Lockfile,
    timestamp: str | None = None,
) -> ReplenishmentSummary:
    """Construct a complete ReplenishmentSummary object.

    Args:
        items: Calculated shortage items sorted deterministically.
        violations: Any detected lockfile violations.
        lockfile: The source lockfile.
        timestamp: Optional explicit ISO timestamp (for deterministic tests).

    Returns:
        Populated ReplenishmentSummary.
    """
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    shorted_items = [it for it in items if it.net_shortage > 0]
    total_cost = float(
        sum((Decimal(str(it.total_cost)) for it in items), Decimal("0.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    )
    critical_count = sum(1 for it in items if it.risk_tier == RiskTier.CRITICAL)
    high_count = sum(1 for it in items if it.risk_tier == RiskTier.HIGH)
    status = "COMPLIANT" if len(violations) == 0 else "VIOLATIONS_DETECTED"

    return ReplenishmentSummary(
        generated_at=timestamp,
        total_skus_analyzed=len(items),
        shorted_skus=len(shorted_items),
        total_replenishment_cost=total_cost,
        critical_items_count=critical_count,
        high_items_count=high_count,
        lockfile_status=status,
        lockfile_checksum=lockfile.checksum,
        violations=violations,
        items=items,
    )


def summary_to_dict(summary: ReplenishmentSummary) -> dict[str, Any]:
    """Convert a ReplenishmentSummary to a clean JSON-serializable dictionary.

    Args:
        summary: The replenishment summary to convert.

    Returns:
        Deterministic dictionary representation.
    """
    return {
        "metadata": {
            "generated_at": summary.generated_at,
            "lockfile_checksum": summary.lockfile_checksum,
            "lockfile_status": summary.lockfile_status,
            "violation_count": len(summary.violations),
        },
        "metrics": {
            "critical_items_count": summary.critical_items_count,
            "high_items_count": summary.high_items_count,
            "shorted_skus": summary.shorted_skus,
            "total_replenishment_cost": summary.total_replenishment_cost,
            "total_skus_analyzed": summary.total_skus_analyzed,
        },
        "violations": [
            {
                "actual": v.actual,
                "details": v.details,
                "expected": v.expected,
                "sku": v.sku,
                "violation_type": v.violation_type.value,
            }
            for v in summary.violations
        ],
        "replenishment_items": [
            {
                "category": it.category,
                "currency": it.currency,
                "description": it.description,
                "gross_demand": it.gross_demand,
                "inbound_po_qty": it.inbound_po_qty,
                "lead_time_days": it.lead_time_days,
                "locked_revision": it.locked_revision,
                "moq": it.moq,
                "net_shortage": it.net_shortage,
                "on_hand_available": it.on_hand_available,
                "replenishment_qty": it.replenishment_qty,
                "risk_score": it.risk_score,
                "risk_tier": it.risk_tier.name,
                "sku": it.sku,
                "supplier_id": it.supplier_id,
                "supplier_name": it.supplier_name,
                "total_cost": it.total_cost,
                "unit_cost": it.unit_cost,
            }
            for it in summary.items
        ],
    }


def export_summary_json(
    summary: ReplenishmentSummary,
    output_path: str | Path,
) -> str:
    """Export summary to a deterministic, formatted JSON file.

    Args:
        summary: The replenishment summary to export.
        output_path: Target filepath.

    Returns:
        JSON string that was written.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    data = summary_to_dict(summary)
    json_str = json.dumps(data, indent=2, sort_keys=True)

    with open(path, "w", encoding="utf-8") as f:
        f.write(json_str + "\n")

    return json_str
