"""Unit tests for shortage computation, MOQ rounding, and risk scoring."""

from __future__ import annotations

from pathlib import Path

import pytest

from procurement_board.calculator import (
    calculate_gross_demand,
    calculate_risk_score,
    compute_shortages,
)
from procurement_board.loader import load_all_fixtures
from procurement_board.models import (
    BOMEntry,
    ComponentRequirement,
    DemandOrder,
    InventoryItem,
    LockedSupplyEntry,
    Lockfile,
    PurchaseOrder,
    RiskTier,
)


def test_calculate_gross_demand_aggregation():
    """Test demand aggregation across multiple orders of same and different assemblies."""
    comp1 = ComponentRequirement(sku="PART-A", quantity_per=2, reference_designator="U1,U2")
    comp2 = ComponentRequirement(sku="PART-B", quantity_per=5, reference_designator="C1-C5")
    bom1 = BOMEntry(
        assembly_id="ASSY-1",
        assembly_name="Assy 1",
        revision="rev-A",
        components=(comp1, comp2),
    )

    comp3 = ComponentRequirement(sku="PART-A", quantity_per=3, reference_designator="U3-U5")
    bom2 = BOMEntry(
        assembly_id="ASSY-2",
        assembly_name="Assy 2",
        revision="rev-A",
        components=(comp3,),
    )

    orders = [
        DemandOrder(order_id="ORD-1", assembly_id="ASSY-1", quantity=100, due_date="2024-12-01", priority="standard"),
        DemandOrder(order_id="ORD-2", assembly_id="ASSY-1", quantity=50, due_date="2024-12-05", priority="urgent"),
        DemandOrder(order_id="ORD-3", assembly_id="ASSY-2", quantity=40, due_date="2024-12-10", priority="low"),
    ]

    demands, prios = calculate_gross_demand(orders, {"ASSY-1": bom1, "ASSY-2": bom2})

    # PART-A: (100 * 2) + (50 * 2) + (40 * 3) = 200 + 100 + 120 = 420
    assert demands["PART-A"] == 420
    # PART-B: (100 * 5) + (50 * 5) = 750
    assert demands["PART-B"] == 750
    # Highest priority for PART-A was urgent (from ORD-2)
    assert prios["PART-A"] == "urgent"
    assert prios["PART-B"] == "urgent"


def test_compute_shortages_ample_inventory(sample_dataset):
    """Test component with excess inventory (CAP-1002) results in 0 net shortage and LOW risk."""
    inv, boms, demand, pos, lockfile = sample_dataset
    shortages = compute_shortages(inv, boms, demand, pos, lockfile)

    cap_items = [it for it in shortages if it.sku == "CAP-1002"]
    assert len(cap_items) == 1
    cap = cap_items[0]

    assert cap.net_shortage == 0
    assert cap.replenishment_qty == 0
    assert cap.total_cost == 0.0
    assert cap.risk_tier == RiskTier.LOW
    assert cap.risk_score == 0.0


def test_compute_shortages_inbound_po_offset(sample_dataset):
    """Test inbound POs correctly offset gross demand and reduce net shortage."""
    inv, boms, demand, pos, lockfile = sample_dataset
    shortages = compute_shortages(inv, boms, demand, pos, lockfile)

    mcu_items = [it for it in shortages if it.sku == "MCU-3201"]
    assert len(mcu_items) == 1
    mcu = mcu_items[0]

    # Gross demand: 500*2 + 300*2 + 400*1 + 150*1 = 1000 + 600 + 400 + 150 = 2150
    assert mcu.gross_demand == 2150
    # On-hand: 1200, reserved: 300 => available = 900
    assert mcu.on_hand_available == 900
    # Inbound PO: 500
    assert mcu.inbound_po_qty == 500
    # Net shortage: 2150 - (900 + 500) = 750
    assert mcu.net_shortage == 750
    # MOQ for MCU is 250 => ceil(750/250) * 250 = 750
    assert mcu.replenishment_qty == 750
    # Cost: 750 * 12.50 = 9375.00
    assert mcu.total_cost == 9375.00
    assert mcu.risk_tier == RiskTier.CRITICAL


def test_moq_batching_exact_and_rounding():
    """Test MOQ rounding logic across exact multiples and remainders."""
    # Setup single item test
    lock = Lockfile(
        lockfile_version="1.0",
        generated_at="",
        checksum="",
        entries={
            "ITEM-MOQ50": LockedSupplyEntry(
                sku="ITEM-MOQ50",
                supplier_id="SUP-1",
                supplier_name="Vendor",
                locked_revision="rev-1",
                unit_cost=10.0,
                lead_time_days=10,
                moq=50,
                currency="USD",
            )
        },
    )

    bom = {
        "ASSY": BOMEntry(
            assembly_id="ASSY",
            assembly_name="Assy",
            revision="1",
            components=(ComponentRequirement("ITEM-MOQ50", 1, ""),),
        )
    }

    # Case A: Shortage = 12 -> Replenishment = 50
    shortages = compute_shortages(
        inventory={"ITEM-MOQ50": InventoryItem("ITEM-MOQ50", "", "", 0, 0, "", "")},
        boms=bom,
        demand_orders=[DemandOrder("1", "ASSY", 12, "", "standard")],
        purchase_orders=[],
        lockfile=lock,
    )
    assert shortages[0].net_shortage == 12
    assert shortages[0].replenishment_qty == 50

    # Case B: Shortage = 50 -> Replenishment = 50
    shortages = compute_shortages(
        inventory={"ITEM-MOQ50": InventoryItem("ITEM-MOQ50", "", "", 0, 0, "", "")},
        boms=bom,
        demand_orders=[DemandOrder("1", "ASSY", 50, "", "standard")],
        purchase_orders=[],
        lockfile=lock,
    )
    assert shortages[0].net_shortage == 50
    assert shortages[0].replenishment_qty == 50

    # Case C: Shortage = 51 -> Replenishment = 100
    shortages = compute_shortages(
        inventory={"ITEM-MOQ50": InventoryItem("ITEM-MOQ50", "", "", 0, 0, "", "")},
        boms=bom,
        demand_orders=[DemandOrder("1", "ASSY", 51, "", "standard")],
        purchase_orders=[],
        lockfile=lock,
    )
    assert shortages[0].net_shortage == 51
    assert shortages[0].replenishment_qty == 100


def test_risk_scoring_tiers():
    """Test risk scoring formula and tier assignments."""
    # Zero shortage is always LOW
    tier, score = calculate_risk_score(100, 0, 30, "urgent")
    assert tier == RiskTier.LOW
    assert score == 0.0

    # High lead time + large shortage + urgent priority -> CRITICAL
    tier, score = calculate_risk_score(1000, 900, 35, "urgent")
    assert tier == RiskTier.CRITICAL
    assert score >= 70.0

    # Moderate shortage + medium lead time + standard -> HIGH
    tier, score = calculate_risk_score(1000, 300, 18, "standard")
    assert tier == RiskTier.HIGH


def test_compute_shortages_unlocked_sku_fallback():
    """Test fallback values when a component is not registered in the lockfile."""
    empty_lock = Lockfile("1.0", "", "sha256:abc", {})
    bom = {
        "ASSY-1": BOMEntry(
            assembly_id="ASSY-1",
            assembly_name="Assy 1",
            revision="rev-A",
            components=(ComponentRequirement("UNLOCKED-SKU", 10, "U1"),),
        )
    }
    shortages = compute_shortages(
        inventory={"UNLOCKED-SKU": InventoryItem("UNLOCKED-SKU", "Desc", "cat", 0, 0, "pcs", "WH-1")},
        boms=bom,
        demand_orders=[DemandOrder("ORD-1", "ASSY-1", 5, "2024-12-01", "standard")],
        purchase_orders=[],
        lockfile=empty_lock,
    )
    assert len(shortages) == 1
    item = shortages[0]
    assert item.sku == "UNLOCKED-SKU"
    assert item.supplier_id == "UNLOCKED"
    assert item.supplier_name == "Unknown Supplier"
    assert item.locked_revision == "N/A"
    assert item.unit_cost == 0.0
    assert item.lead_time_days == 0
    assert item.moq == 1


def test_calculate_gross_demand_missing_bom_skipped():
    """Test that demand order referencing unknown assembly warns and is skipped."""
    orders = [DemandOrder("ORD-X", "NONEXISTENT-ASSY", 100, "", "standard")]
    with pytest.warns(UserWarning, match="unknown assembly 'NONEXISTENT-ASSY'"):
        demands, prios = calculate_gross_demand(orders, {})
    assert len(demands) == 0
    assert len(prios) == 0


def test_compute_shortages_ignores_inactive_pos():
    """Test that cancelled and draft POs are excluded from inbound supply."""
    lock = Lockfile(
        lockfile_version="1.0",
        generated_at="2024-11-01T00:00:00Z",
        checksum="sha256:abc",
        entries={
            "SKU-1": LockedSupplyEntry("SKU-1", "SUP-1", "Sup", "rev-A", 10.0, 5, 1, "USD")
        },
    )
    bom = {
        "ASSY": BOMEntry("ASSY", "Assy", "1", (ComponentRequirement("SKU-1", 1, ""),))
    }
    pos = [
        PurchaseOrder("PO-1", "SKU-1", 30, "SUP-1", "Sup", "2024-12-01", "confirmed"),
        PurchaseOrder("PO-2", "SKU-1", 50, "SUP-1", "Sup", "2024-12-01", "cancelled"),
        PurchaseOrder("PO-3", "SKU-1", 20, "SUP-1", "Sup", "2024-12-01", "draft"),
    ]
    shortages = compute_shortages(
        inventory={"SKU-1": InventoryItem("SKU-1", "", "", 10, 0, "pcs", "WH-1")},
        boms=bom,
        demand_orders=[DemandOrder("ORD-1", "ASSY", 100, "", "standard")],
        purchase_orders=pos,
        lockfile=lock,
    )
    assert shortages[0].inbound_po_qty == 30
    assert shortages[0].net_shortage == 60


def test_calculate_risk_score_urgent_lead_time_critical_edge():
    """Test CRITICAL tier edge: urgent priority with lead time >= 21 days even with small shortage ratio."""
    # gross_demand=10000, net_shortage=50 -> shortage ratio is 0.005 (0.2 pts)
    # lead_time=21 -> (21/35)*30 = 18 pts
    # urgent -> 30 pts
    # Total score = 0.2 + 18 + 30 = 48.2 (which is < 60), but urgent + lead_time >= 21 triggers CRITICAL!
    tier, score = calculate_risk_score(10000, 50, 21, "urgent")
    assert tier == RiskTier.CRITICAL
    assert score < 60.0


def test_calculate_risk_score_zero_gross_demand():
    """Test risk score calculation when gross demand is zero but net shortage is positive."""
    tier, score = calculate_risk_score(0, 10, 10, "standard")
    assert tier == RiskTier.CRITICAL
    assert score > 60.0


def test_deterministic_ordering(sample_dataset):
    """Test that shortage items are strictly ordered by (-risk_score, -net_shortage, sku)."""
    inv, boms, demand, pos, lockfile = sample_dataset
    shortages = compute_shortages(inv, boms, demand, pos, lockfile)

    for i in range(len(shortages) - 1):
        a = shortages[i]
        b = shortages[i + 1]
        if a.risk_score != b.risk_score:
            assert a.risk_score >= b.risk_score
        elif a.net_shortage != b.net_shortage:
            assert a.net_shortage >= b.net_shortage
        else:
            assert a.sku <= b.sku


def test_moq_zero_returns_net_shortage():
    """Test that MOQ of 0 uses net_shortage directly instead of multiplying to 0."""
    lock = Lockfile(
        lockfile_version="1.0",
        generated_at="2024-11-01T00:00:00Z",
        checksum="sha256:abc",
        entries={
            "ITEM-MOQ0": LockedSupplyEntry(
                "ITEM-MOQ0", "SUP-1", "Sup", "rev-A", 2.0, 5, 0, "USD"
            )
        },
    )
    bom = {
        "ASSY": BOMEntry(
            assembly_id="ASSY",
            assembly_name="Assy",
            revision="1",
            components=(ComponentRequirement("ITEM-MOQ0", 1, ""),),
        )
    }
    shortages = compute_shortages(
        inventory={"ITEM-MOQ0": InventoryItem("ITEM-MOQ0", "", "", 0, 0, "", "")},
        boms=bom,
        demand_orders=[DemandOrder("1", "ASSY", 17, "", "standard")],
        purchase_orders=[],
        lockfile=lock,
    )
    assert shortages[0].net_shortage == 17
    assert shortages[0].replenishment_qty == 17
    assert shortages[0].total_cost == 34.0
