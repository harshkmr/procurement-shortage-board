"""Deterministic procurement shortage and net requirements calculator."""

from __future__ import annotations

import math
import warnings
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Sequence

ACTIVE_PO_STATUSES: frozenset[str] = frozenset({"open", "confirmed", "in_transit", "partial"})

from procurement_board.models import (
    BOMEntry,
    DemandOrder,
    InventoryItem,
    LockedSupplyEntry,
    Lockfile,
    PurchaseOrder,
    RiskTier,
    ShortageItem,
)


def calculate_gross_demand(
    demand_orders: Sequence[DemandOrder],
    boms: dict[str, BOMEntry],
) -> tuple[dict[str, int], dict[str, str]]:
    """Aggregate total gross component demand and highest urgency per SKU.

    Args:
        demand_orders: List of production demand orders.
        boms: Dictionary mapping assembly_id to BOMEntry.

    Returns:
        Tuple of (gross_demand_by_sku, highest_priority_by_sku).
    """
    gross_demand: dict[str, int] = {}
    priorities: dict[str, str] = {}

    priority_weights = {"urgent": 3, "standard": 2, "low": 1}

    for order in demand_orders:
        bom = boms.get(order.assembly_id)
        if not bom:
            warnings.warn(
                f"Demand order '{order.order_id}' references unknown assembly '{order.assembly_id}'",
                UserWarning,
                stacklevel=2,
            )
            continue

        order_prio = order.priority.lower()
        for comp in bom.components:
            needed = order.quantity * comp.quantity_per
            gross_demand[comp.sku] = gross_demand.get(comp.sku, 0) + needed

            curr_prio = priorities.get(comp.sku, "low")
            if priority_weights.get(order_prio, 1) > priority_weights.get(curr_prio, 1):
                priorities[comp.sku] = order_prio

    return gross_demand, priorities


def calculate_risk_score(
    gross_demand: int,
    net_shortage: int,
    lead_time_days: int,
    priority: str,
) -> tuple[RiskTier, float]:
    """Calculate deterministic risk score (0.0 to 100.0) and RiskTier.

    Args:
        gross_demand: Total required units.
        net_shortage: Uncovered units.
        lead_time_days: Supplier delivery lead time in calendar days.
        priority: Highest order urgency ('urgent', 'standard', 'low').

    Returns:
        Tuple of (RiskTier, risk_score).
    """
    if net_shortage <= 0:
        return RiskTier.LOW, 0.0

    # 1. Shortage Severity (0 - 40 points)
    if gross_demand > 0:
        shortage_ratio = min(1.0, net_shortage / gross_demand)
    else:
        shortage_ratio = 1.0
    shortage_pts = shortage_ratio * 40.0

    # 2. Lead Time Factor (0 - 30 points)
    # 35 days or more gives max lead time risk
    lead_time_pts = min(30.0, (lead_time_days / 35.0) * 30.0)

    # 3. Urgency / Production Impact (0 - 30 points)
    prio_lower = priority.lower()
    if prio_lower == "urgent":
        urgency_pts = 30.0
    elif prio_lower == "standard":
        urgency_pts = 18.0
    else:
        urgency_pts = 8.0

    raw_score = round(shortage_pts + lead_time_pts + urgency_pts, 2)
    score = min(100.0, max(0.0, raw_score))

    # Determine Tier
    if score >= 60.0 or (net_shortage > 0 and priority.lower() == "urgent" and lead_time_days >= 21):
        tier = RiskTier.CRITICAL
    elif score >= 40.0 or (net_shortage > 0 and lead_time_days >= 14):
        tier = RiskTier.HIGH
    elif net_shortage > 0:
        tier = RiskTier.MEDIUM
    else:
        tier = RiskTier.LOW

    return tier, score


def compute_shortages(
    inventory: dict[str, InventoryItem],
    boms: dict[str, BOMEntry],
    demand_orders: Sequence[DemandOrder],
    purchase_orders: Iterable[PurchaseOrder],
    lockfile: Lockfile,
) -> tuple[ShortageItem, ...]:
    """Compute component shortages deterministically across all SKUs.

    Args:
        inventory: Dictionary of on-hand inventory indexed by SKU.
        boms: Dictionary of BOM entries indexed by assembly_id.
        demand_orders: Sequence of production demand orders.
        purchase_orders: Inbound purchase orders.
        lockfile: The locked supplier dependency file.

    Returns:
        Tuple of ShortageItem objects, deterministically sorted by:
        (-risk_score, -net_shortage, sku).
    """
    # 1. Gross Demand
    gross_demands, priorities = calculate_gross_demand(demand_orders, boms)

    # 2. Inbound POs aggregated by SKU (active statuses only)
    inbound_pos: dict[str, int] = {}
    for po in purchase_orders:
        if po.status.lower() not in ACTIVE_PO_STATUSES:
            continue
        inbound_pos[po.sku] = inbound_pos.get(po.sku, 0) + po.quantity

    # 3. Collect all SKUs that need evaluation:
    # All SKUs in lockfile, inventory, or demand
    all_skus: set[str] = set(lockfile.entries.keys()) | set(inventory.keys()) | set(gross_demands.keys())

    results: list[ShortageItem] = []

    for sku in sorted(all_skus):
        gross_demand = gross_demands.get(sku, 0)

        # Inventory
        inv_item = inventory.get(sku)
        on_hand_avail = inv_item.available if inv_item else 0
        desc = inv_item.description if inv_item else sku
        cat = inv_item.category if inv_item else "general"

        # Inbound POs
        inbound_qty = inbound_pos.get(sku, 0)

        # Net shortage
        total_supply = on_hand_avail + inbound_qty
        net_shortage = max(0, gross_demand - total_supply)

        # Locked supply info
        locked = lockfile.entries.get(sku)
        if locked:
            supplier_id = locked.supplier_id
            supplier_name = locked.supplier_name
            locked_rev = locked.locked_revision
            unit_cost = locked.unit_cost
            lead_time_days = locked.lead_time_days
            moq = locked.moq
            currency = locked.currency
        else:
            supplier_id = "UNLOCKED"
            supplier_name = "Unknown Supplier"
            locked_rev = "N/A"
            unit_cost = 0.0
            lead_time_days = 0
            moq = 1
            currency = "USD"

        # Replenishment calculation with MOQ batching
        if net_shortage > 0:
            if moq > 0:
                replenishment_qty = math.ceil(net_shortage / moq) * moq
            else:
                replenishment_qty = net_shortage
        else:
            replenishment_qty = 0

        total_cost = float(
            (Decimal(replenishment_qty) * Decimal(str(unit_cost))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )

        # Risk scoring
        priority = priorities.get(sku, "standard")
        risk_tier, risk_score = calculate_risk_score(
            gross_demand=gross_demand,
            net_shortage=net_shortage,
            lead_time_days=lead_time_days,
            priority=priority,
        )

        results.append(
            ShortageItem(
                sku=sku,
                description=desc,
                category=cat,
                gross_demand=gross_demand,
                on_hand_available=on_hand_avail,
                inbound_po_qty=inbound_qty,
                net_shortage=net_shortage,
                replenishment_qty=replenishment_qty,
                unit_cost=unit_cost,
                total_cost=total_cost,
                lead_time_days=lead_time_days,
                supplier_id=supplier_id,
                supplier_name=supplier_name,
                locked_revision=locked_rev,
                moq=moq,
                risk_tier=risk_tier,
                risk_score=risk_score,
                currency=currency,
            )
        )

    # Sort deterministically:
    # 1. Risk score descending (-risk_score)
    # 2. Net shortage descending (-net_shortage)
    # 3. SKU ascending (sku)
    results.sort(key=lambda item: (-item.risk_score, -item.net_shortage, item.sku))

    return tuple(results)
