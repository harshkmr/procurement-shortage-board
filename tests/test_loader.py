"""Unit tests for ERP fixture and lockfile loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from procurement_board.exceptions import FixtureLoadError, LockfileIntegrityError
from procurement_board.loader import (
    load_all_fixtures,
    load_bom,
    load_demand,
    load_inventory,
    load_lockfile,
    load_purchase_orders,
)


def test_load_inventory_success(erp_dir: Path):
    """Test loading valid inventory fixture."""
    inv = load_inventory(erp_dir / "inventory.json")
    assert len(inv) == 12
    assert "MCU-3201" in inv
    item = inv["MCU-3201"]
    assert item.on_hand == 1200
    assert item.reserved == 300
    assert item.available == 900
    assert item.warehouse == "WH-01"


def test_load_inventory_available_floor(tmp_path: Path):
    """Test that available stock floors at zero when reserved exceeds on_hand."""
    test_file = tmp_path / "inv.json"
    test_file.write_text(
        json.dumps([{"sku": "TEST-1", "on_hand": 50, "reserved": 100}]),
        encoding="utf-8",
    )
    inv = load_inventory(test_file)
    assert inv["TEST-1"].available == 0


def test_load_inventory_missing_file(tmp_path: Path):
    """Test loading non-existent inventory file raises FixtureLoadError."""
    with pytest.raises(FixtureLoadError) as exc_info:
        load_inventory(tmp_path / "nonexistent.json")
    assert "File not found" in str(exc_info.value)


def test_load_inventory_invalid_json(tmp_path: Path):
    """Test loading malformed JSON raises FixtureLoadError."""
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{ broken json", encoding="utf-8")
    with pytest.raises(FixtureLoadError) as exc_info:
        load_inventory(bad_file)
    assert "Invalid JSON" in str(exc_info.value)


def test_load_inventory_invalid_root_type(tmp_path: Path):
    """Test loading JSON with root dict instead of list raises FixtureLoadError."""
    bad_file = tmp_path / "root_dict.json"
    bad_file.write_text(json.dumps({"sku": "TEST"}), encoding="utf-8")
    with pytest.raises(FixtureLoadError) as exc_info:
        load_inventory(bad_file)
    assert "Expected top-level JSON array" in str(exc_info.value)


def test_load_inventory_missing_required_key(tmp_path: Path):
    """Test missing required SKU field raises FixtureLoadError."""
    bad_file = tmp_path / "missing_sku.json"
    bad_file.write_text(json.dumps([{"on_hand": 100}]), encoding="utf-8")
    with pytest.raises(FixtureLoadError) as exc_info:
        load_inventory(bad_file)
    assert "Missing required field" in str(exc_info.value)


def test_load_bom_success(erp_dir: Path):
    """Test loading valid BOM entries."""
    boms = load_bom(erp_dir / "bom.json")
    assert len(boms) == 3
    assert "ASSY-CTRL-500" in boms
    ctrl = boms["ASSY-CTRL-500"]
    assert ctrl.revision == "rev-B"
    assert len(ctrl.components) == 7
    skus = [c.sku for c in ctrl.components]
    assert "MCU-3201" in skus
    assert "CAP-1002" in skus


def test_load_demand_success(erp_dir: Path):
    """Test loading production demand orders."""
    demand = load_demand(erp_dir / "demand.json")
    assert len(demand) == 5
    assert demand[0].order_id == "PO-2024-0451"
    assert demand[0].quantity == 500
    assert demand[0].priority == "standard"
    assert demand[1].priority == "urgent"


def test_load_purchase_orders_success(erp_dir: Path):
    """Test loading open purchase orders."""
    pos = load_purchase_orders(erp_dir / "purchase_orders.json")
    assert len(pos) == 4
    assert pos[0].po_id == "INBOUND-8830"
    assert pos[0].sku == "MCU-3201"
    assert pos[0].quantity == 500
    assert pos[0].supplier_id == "SUP-001"


def test_load_lockfile_success(lockfile_path: Path):
    """Test loading valid supply_dependencies.lock."""
    lock = load_lockfile(lockfile_path)
    assert lock.lockfile_version == "1.0"
    assert lock.checksum.startswith("sha256:")
    assert len(lock.entries) == 12
    assert "MCU-3201" in lock.entries
    mcu = lock.entries["MCU-3201"]
    assert mcu.supplier_id == "SUP-001"
    assert mcu.locked_revision == "rev-B"
    assert mcu.unit_cost == 12.50
    assert mcu.lead_time_days == 21
    assert mcu.moq == 250


def test_load_lockfile_invalid_schema(tmp_path: Path):
    """Test lockfile missing entries dictionary raises LockfileIntegrityError."""
    bad_file = tmp_path / "bad.lock"
    bad_file.write_text(json.dumps({"lockfile_version": "1.0"}), encoding="utf-8")
    with pytest.raises(LockfileIntegrityError):
        load_lockfile(bad_file)


def test_load_all_fixtures_integration(erp_dir: Path, lockfile_path: Path):
    """Test all fixtures load and cross-reference successfully."""
    inv, boms, demand, pos, lock = load_all_fixtures(erp_dir, lockfile_path)
    assert len(inv) == 12
    assert len(boms) == 3
    assert len(demand) == 5
    assert len(pos) == 4
    assert len(lock.entries) == 12
