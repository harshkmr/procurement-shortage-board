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


def test_load_lockfile_checksum_mismatch(tmp_path: Path, lockfile_path: Path):
    """Test tampered lockfile checksum raises LockfileIntegrityError."""
    data = json.loads(lockfile_path.read_text(encoding="utf-8"))
    data["checksum"] = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    tampered_file = tmp_path / "tampered.lock"
    tampered_file.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(LockfileIntegrityError, match="checksum mismatch"):
        load_lockfile(tampered_file)


def test_load_all_fixtures_integration(erp_dir: Path, lockfile_path: Path):
    """Test all fixtures load and cross-reference successfully."""
    inv, boms, demand, pos, lock = load_all_fixtures(erp_dir, lockfile_path)
    assert len(inv) == 12
    assert len(boms) == 3
    assert len(demand) == 5
    assert len(pos) == 4
    assert len(lock.entries) == 12


def test_read_json_unexpected_read_error(monkeypatch, tmp_path: Path):
    """Test unexpected OSError raises FixtureLoadError with 'Unexpected read error'."""
    from procurement_board.loader import _read_json
    test_file = tmp_path / "dummy.json"
    test_file.touch()

    def mock_open(*args, **kwargs):
        raise OSError("Disk read error")

    monkeypatch.setattr("builtins.open", mock_open)
    with pytest.raises(FixtureLoadError, match="Unexpected read error"):
        _read_json(test_file)


def test_load_inventory_item_not_dict(tmp_path: Path):
    """Test inventory item not being a dict raises FixtureLoadError."""
    bad_file = tmp_path / "inv_not_dict.json"
    bad_file.write_text(json.dumps(["string_item"]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="must be an object"):
        load_inventory(bad_file)


def test_load_inventory_invalid_value(tmp_path: Path):
    """Test inventory item with invalid numeric value raises FixtureLoadError."""
    bad_file = tmp_path / "inv_bad_val.json"
    bad_file.write_text(json.dumps([{"sku": "A", "on_hand": "NOT_AN_INT"}]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="Invalid field value"):
        load_inventory(bad_file)


def test_load_bom_error_branches(tmp_path: Path):
    """Test BOM error branches: invalid root, non-dict entry, non-list components, bad component."""
    f1 = tmp_path / "bom_root.json"
    f1.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="Expected top-level JSON array"):
        load_bom(f1)

    f2 = tmp_path / "bom_not_dict.json"
    f2.write_text(json.dumps(["not a dict"]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="must be an object"):
        load_bom(f2)

    f3 = tmp_path / "bom_comps_not_list.json"
    f3.write_text(json.dumps([{"assembly_id": "A1", "components": "string"}]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="must be a list"):
        load_bom(f3)

    f4 = tmp_path / "bom_comp_not_dict.json"
    f4.write_text(json.dumps([{"assembly_id": "A1", "components": [123]}]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="must be an object"):
        load_bom(f4)

    f5 = tmp_path / "bom_comp_bad_val.json"
    f5.write_text(json.dumps([{"assembly_id": "A1", "components": [{"sku": "S", "quantity_per": "bad"}]}]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="Invalid field value"):
        load_bom(f5)


def test_load_demand_error_branches(tmp_path: Path):
    """Test demand error branches: invalid root, non-dict order, bad value."""
    f1 = tmp_path / "dem_root.json"
    f1.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="Expected top-level JSON array"):
        load_demand(f1)

    f2 = tmp_path / "dem_not_dict.json"
    f2.write_text(json.dumps(["not a dict"]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="must be an object"):
        load_demand(f2)

    f3 = tmp_path / "dem_bad_val.json"
    f3.write_text(json.dumps([{"order_id": "O1", "assembly_id": "A1", "quantity": "bad"}]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="Invalid field value"):
        load_demand(f3)


def test_load_purchase_orders_error_branches(tmp_path: Path):
    """Test PO error branches: non-dict item, invalid value."""
    f1 = tmp_path / "po_root.json"
    f1.write_text(json.dumps("not a list or dict"), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="Expected top-level JSON array"):
        load_purchase_orders(f1)

    f2 = tmp_path / "po_not_dict.json"
    f2.write_text(json.dumps(["not a dict"]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="must be an object"):
        load_purchase_orders(f2)

    f3 = tmp_path / "po_bad_val.json"
    f3.write_text(json.dumps([{"po_id": "P1", "sku": "S1", "supplier_id": "SUP1", "quantity": "bad"}]), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="Invalid field value"):
        load_purchase_orders(f3)


def test_load_lockfile_error_branches(tmp_path: Path):
    """Test lockfile error branches: entry not dict, bad value."""
    f1 = tmp_path / "lock_entry_not_dict.json"
    f1.write_text(json.dumps({"entries": {"SKU1": "not a dict"}}), encoding="utf-8")
    with pytest.raises(LockfileIntegrityError, match="must be a dictionary"):
        load_lockfile(f1, verify_checksum=False)

    f2 = tmp_path / "lock_bad_val.json"
    f2.write_text(json.dumps({"entries": {"SKU1": {"supplier_id": "S1", "unit_cost": "bad"}}}), encoding="utf-8")
    with pytest.raises(LockfileIntegrityError, match="Invalid value type"):
        load_lockfile(f2, verify_checksum=False)


def test_load_lockfile_missing_checksum_rejected(tmp_path: Path):
    """Test missing or empty checksum raises LockfileIntegrityError when verification is enabled."""
    f = tmp_path / "lock_no_checksum.json"
    f.write_text(json.dumps({"entries": {"SKU1": {"supplier_id": "S1"}}}), encoding="utf-8")
    with pytest.raises(LockfileIntegrityError, match="missing or empty"):
        load_lockfile(f, verify_checksum=True)
