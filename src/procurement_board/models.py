"""Domain models for the procurement shortage board.

All models are frozen dataclasses for immutability and deterministic hashing.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any


class RiskTier(enum.Enum):
    """Risk classification for component shortages.

    Ordered from most severe to least severe.
    Comparison operators reflect severity: CRITICAL > HIGH > MEDIUM > LOW.
    """

    CRITICAL = 4
    HIGH = 3
    MEDIUM = 2
    LOW = 1

    def __lt__(self, other: "RiskTier") -> bool:
        if not isinstance(other, RiskTier):
            return NotImplemented
        return self.value < other.value

    def __le__(self, other: "RiskTier") -> bool:
        if not isinstance(other, RiskTier):
            return NotImplemented
        return self.value <= other.value

    def __gt__(self, other: "RiskTier") -> bool:
        if not isinstance(other, RiskTier):
            return NotImplemented
        return self.value > other.value

    def __ge__(self, other: "RiskTier") -> bool:
        if not isinstance(other, RiskTier):
            return NotImplemented
        return self.value >= other.value


class ViolationType(enum.Enum):
    """Types of lockfile violations."""

    UNAPPROVED_SUPPLIER = "UNAPPROVED_SUPPLIER"
    REVISION_MISMATCH = "REVISION_MISMATCH"
    UNREGISTERED_SKU = "UNREGISTERED_SKU"


@dataclass(frozen=True)
class InventoryItem:
    """A single component in the warehouse inventory.

    Attributes:
        sku: Stock keeping unit identifier.
        description: Human-readable component description.
        category: Component category (semiconductors, mechanical, etc.).
        on_hand: Total physical quantity in warehouse.
        reserved: Quantity already allocated to existing orders.
        unit_of_measure: Unit of measure (pcs, kg, m, etc.).
        warehouse: Warehouse location code.
    """

    sku: str
    description: str
    category: str
    on_hand: int
    reserved: int
    unit_of_measure: str
    warehouse: str

    @property
    def available(self) -> int:
        """Net available quantity (on_hand minus reserved, floored at 0)."""
        return max(0, self.on_hand - self.reserved)


@dataclass(frozen=True)
class ComponentRequirement:
    """A single component requirement within a BOM."""

    sku: str
    quantity_per: int
    reference_designator: str


@dataclass(frozen=True)
class BOMEntry:
    """Bill of Materials for an assembly."""

    assembly_id: str
    assembly_name: str
    revision: str
    components: tuple[ComponentRequirement, ...]


@dataclass(frozen=True)
class DemandOrder:
    """A production demand order for an assembly."""

    order_id: str
    assembly_id: str
    quantity: int
    due_date: str
    priority: str


@dataclass(frozen=True)
class PurchaseOrder:
    """An inbound purchase order from a supplier."""

    po_id: str
    sku: str
    quantity: int
    supplier_id: str
    supplier_name: str
    expected_delivery: str
    status: str
    revision: str = ""


@dataclass(frozen=True)
class LockedSupplyEntry:
    """A locked supply chain entry from supply_dependencies.lock."""

    sku: str
    supplier_id: str
    supplier_name: str
    locked_revision: str
    unit_cost: float
    lead_time_days: int
    moq: int
    currency: str


@dataclass(frozen=True)
class Lockfile:
    """Parsed supply_dependencies.lock file.

    Note: ``entries`` is a regular ``dict`` (mutable container) inside a frozen
    dataclass.  This is an intentional design choice — the ``dict`` is built
    once during construction and never mutated afterwards.  Using a frozen
    dataclass still prevents *reassignment* of the attribute, and the dict
    contents are themselves frozen ``LockedSupplyEntry`` instances, so the
    overall object graph is effectively immutable in practice.
    """

    lockfile_version: str
    generated_at: str
    checksum: str
    entries: dict[str, LockedSupplyEntry]


@dataclass(frozen=True)
class LockViolationRecord:
    """A record of a lockfile violation found during validation."""

    sku: str
    violation_type: ViolationType
    expected: str
    actual: str
    details: str


@dataclass(frozen=True)
class ShortageItem:
    """Calculated shortage result for a single component."""

    sku: str
    description: str
    category: str
    gross_demand: int
    on_hand_available: int
    inbound_po_qty: int
    net_shortage: int
    replenishment_qty: int
    unit_cost: float
    total_cost: float
    lead_time_days: int
    supplier_id: str
    supplier_name: str
    locked_revision: str
    moq: int
    risk_tier: RiskTier
    risk_score: float
    currency: str


@dataclass(frozen=True)
class ReplenishmentSummary:
    """Complete replenishment summary for the shortage board."""

    generated_at: str
    total_skus_analyzed: int
    shorted_skus: int
    total_replenishment_cost: float
    critical_items_count: int
    high_items_count: int
    lockfile_status: str
    lockfile_checksum: str
    violations: tuple[LockViolationRecord, ...]
    items: tuple[ShortageItem, ...]
