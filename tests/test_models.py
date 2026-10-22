"""Unit tests for domain models, dataclass immutability, and enums."""

from __future__ import annotations

import dataclasses

import pytest

from procurement_board.models import (
    BOMEntry,
    ComponentRequirement,
    DemandOrder,
    InventoryItem,
    LockedSupplyEntry,
    Lockfile,
    LockViolationRecord,
    PurchaseOrder,
    ReplenishmentSummary,
    RiskTier,
    ShortageItem,
    ViolationType,
)


def test_risk_tier_comparison_operators():
    """Test full suite of comparison operators for RiskTier enum."""
    assert RiskTier.CRITICAL > RiskTier.HIGH
    assert RiskTier.HIGH > RiskTier.MEDIUM
    assert RiskTier.MEDIUM > RiskTier.LOW

    assert RiskTier.LOW < RiskTier.MEDIUM
    assert RiskTier.MEDIUM < RiskTier.HIGH
    assert RiskTier.HIGH < RiskTier.CRITICAL

    assert RiskTier.HIGH >= RiskTier.HIGH
    assert RiskTier.HIGH <= RiskTier.HIGH
    assert RiskTier.CRITICAL >= RiskTier.HIGH
    assert RiskTier.LOW <= RiskTier.MEDIUM

    # Non-RiskTier comparison returns False or raises TypeError
    with pytest.raises(TypeError):
        _ = RiskTier.CRITICAL > "NOT_A_TIER"

    with pytest.raises(TypeError):
        _ = RiskTier.LOW < 99

    with pytest.raises(TypeError):
        _ = RiskTier.MEDIUM >= 2

    with pytest.raises(TypeError):
        _ = RiskTier.HIGH <= None


def test_inventory_item_available_property():
    """Test InventoryItem available property calculates net quantity floored at zero."""
    item1 = InventoryItem(
        sku="TEST-SKU",
        description="Test part",
        category="misc",
        on_hand=500,
        reserved=200,
        unit_of_measure="pcs",
        warehouse="WH-1",
    )
    assert item1.available == 300

    # Reserved exceeds on-hand -> floored at 0
    item2 = InventoryItem(
        sku="TEST-SKU",
        description="Test part",
        category="misc",
        on_hand=100,
        reserved=350,
        unit_of_measure="pcs",
        warehouse="WH-1",
    )
    assert item2.available == 0


def test_frozen_dataclass_immutability():
    """Test that all key domain models are frozen and reject in-place attribute mutations."""
    inv = InventoryItem("SKU1", "desc", "cat", 10, 2, "pcs", "WH-1")
    with pytest.raises(dataclasses.FrozenInstanceError):
        inv.on_hand = 20  # type: ignore

    shortage = ShortageItem(
        sku="SKU1",
        description="desc",
        category="cat",
        gross_demand=100,
        on_hand_available=10,
        inbound_po_qty=0,
        net_shortage=90,
        replenishment_qty=100,
        unit_cost=5.0,
        total_cost=500.0,
        lead_time_days=14,
        supplier_id="SUP-1",
        supplier_name="Vendor",
        locked_revision="rev-A",
        moq=50,
        risk_tier=RiskTier.HIGH,
        risk_score=55.0,
        currency="USD",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        shortage.net_shortage = 0  # type: ignore

    violation = LockViolationRecord(
        sku="SKU1",
        violation_type=ViolationType.UNAPPROVED_SUPPLIER,
        expected="SUP-1",
        actual="SUP-9",
        details="Unauthorized vendor",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        violation.expected = "SUP-2"  # type: ignore

    summary = ReplenishmentSummary(
        generated_at="2024-11-01T00:00:00Z",
        total_skus_analyzed=1,
        shorted_skus=1,
        total_replenishment_cost=500.0,
        critical_items_count=0,
        high_items_count=1,
        lockfile_status="COMPLIANT",
        lockfile_checksum="sha256:abc",
        violations=(),
        items=(shortage,),
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        summary.total_replenishment_cost = 0.0  # type: ignore


def test_violation_types_enum():
    """Test ViolationType enum contains expected constants."""
    assert ViolationType.UNAPPROVED_SUPPLIER.value == "UNAPPROVED_SUPPLIER"
    assert ViolationType.REVISION_MISMATCH.value == "REVISION_MISMATCH"
    assert ViolationType.UNREGISTERED_SKU.value == "UNREGISTERED_SKU"


def test_locked_supply_entry_and_lockfile():
    """Test LockedSupplyEntry attributes and Lockfile encapsulation."""
    entry = LockedSupplyEntry(
        sku="MCU-1",
        supplier_id="SUP-1",
        supplier_name="Apex",
        locked_revision="rev-B",
        unit_cost=12.50,
        lead_time_days=21,
        moq=250,
        currency="USD",
    )
    assert entry.moq == 250
    assert entry.unit_cost == 12.50

    lock = Lockfile("1.0", "2024-11-01T00:00:00Z", "sha256:123", {"MCU-1": entry})
    assert lock.lockfile_version == "1.0"
    assert len(lock.entries) == 1
