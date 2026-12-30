"""Procurement Shortage Board — deterministic shortage analysis with ImageMagick rendering."""

from procurement_board.calculator import calculate_risk_score, compute_shortages
from procurement_board.exceptions import (
    FixtureLoadError,
    LockfileIntegrityError,
    LockfileViolation,
    ProcurementBoardError,
    RendererError,
    ShortageCalculationError,
)
from procurement_board.loader import (
    load_all_fixtures,
    load_bom,
    load_demand,
    load_inventory,
    load_lockfile,
    load_purchase_orders,
)
from procurement_board.lockfile import (
    enforce_strict_compliance,
    validate_lockfile_compliance,
)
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
from procurement_board.png_metadata import extract_png_metadata, inject_png_metadata
from procurement_board.renderer import render_shortage_board_image
from procurement_board.summary import build_replenishment_summary, export_summary_json

__version__ = "1.1.0"

__all__ = [
    "BOMEntry",
    "ComponentRequirement",
    "DemandOrder",
    "FixtureLoadError",
    "InventoryItem",
    "LockViolationRecord",
    "LockedSupplyEntry",
    "Lockfile",
    "LockfileIntegrityError",
    "LockfileViolation",
    "ProcurementBoardError",
    "PurchaseOrder",
    "RendererError",
    "ReplenishmentSummary",
    "RiskTier",
    "ShortageCalculationError",
    "ShortageItem",
    "ViolationType",
    "__version__",
    "build_replenishment_summary",
    "calculate_risk_score",
    "compute_shortages",
    "enforce_strict_compliance",
    "export_summary_json",
    "extract_png_metadata",
    "inject_png_metadata",
    "load_all_fixtures",
    "load_bom",
    "load_demand",
    "load_inventory",
    "load_lockfile",
    "load_purchase_orders",
    "render_shortage_board_image",
    "validate_lockfile_compliance",
]
