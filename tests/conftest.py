"""Shared pytest fixtures for the Procurement Shortage Board test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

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
    ShortageItem,
)

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


@pytest.fixture
def fixtures_root() -> Path:
    """Path to fixtures root directory."""
    return FIXTURES_DIR


@pytest.fixture
def erp_dir() -> Path:
    """Path to valid ERP fixtures directory."""
    return FIXTURES_DIR / "erp"


@pytest.fixture
def lockfile_path() -> Path:
    """Path to valid supply_dependencies.lock file."""
    return FIXTURES_DIR / "supply_dependencies.lock"


@pytest.fixture
def bad_fixtures_dir() -> Path:
    """Path to bad/negative fixtures directory."""
    return FIXTURES_DIR / "bad_fixtures"


@pytest.fixture
def sample_dataset(erp_dir: Path, lockfile_path: Path):
    """Load the full valid ERP dataset and lockfile."""
    return load_all_fixtures(erp_dir, lockfile_path)


@pytest.fixture
def sample_lockfile() -> Lockfile:
    """In-memory valid lockfile with two test entries."""
    entries = {
        "MCU-3201": LockedSupplyEntry(
            sku="MCU-3201",
            supplier_id="SUP-001",
            supplier_name="Apex Semiconductors",
            locked_revision="rev-B",
            unit_cost=12.50,
            lead_time_days=21,
            moq=250,
            currency="USD",
        ),
        "RES-4410": LockedSupplyEntry(
            sku="RES-4410",
            supplier_id="SUP-002",
            supplier_name="Keramik Passives GmbH",
            locked_revision="rev-A",
            unit_cost=0.01,
            lead_time_days=7,
            moq=1000,
            currency="USD",
        ),
    }
    return Lockfile(
        lockfile_version="1.0",
        generated_at="2024-11-01T00:00:00Z",
        checksum="sha256:testchecksum1234567890abcdef",
        entries=entries,
    )


@pytest.fixture
def sample_shortage_item() -> ShortageItem:
    """In-memory sample critical ShortageItem."""
    return ShortageItem(
        sku="MCU-3201",
        description="ARM Cortex-M4 Microcontroller 168MHz",
        category="semiconductors",
        gross_demand=2150,
        on_hand_available=900,
        inbound_po_qty=500,
        net_shortage=750,
        replenishment_qty=750,
        unit_cost=12.50,
        total_cost=9375.00,
        lead_time_days=21,
        supplier_id="SUP-001",
        supplier_name="Apex Semiconductors",
        locked_revision="rev-B",
        moq=250,
        risk_tier=RiskTier.CRITICAL,
        risk_score=75.5,
        currency="USD",
    )
