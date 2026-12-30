"""ERP fixture exports and lockfile loader with schema validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, TypeAlias

from procurement_board.exceptions import FixtureLoadError, LockfileIntegrityError
from procurement_board.models import (
    BOMEntry,
    ComponentRequirement,
    DemandOrder,
    InventoryItem,
    LockedSupplyEntry,
    Lockfile,
    PurchaseOrder,
)

JsonValue: TypeAlias = dict[str, Any] | list[Any] | str | int | float | bool | None


def calculate_lockfile_checksum(raw_entries: dict[str, Any]) -> str:
    """Calculate deterministic SHA-256 checksum over canonical lockfile entries."""
    canonical = json.dumps(raw_entries, sort_keys=True, separators=(",", ":"))
    return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


def _read_json(filepath: Path) -> JsonValue:
    """Read and parse a JSON file safely."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError as err:
        raise FixtureLoadError(str(filepath), f"File not found: {err}") from err
    except json.JSONDecodeError as err:
        raise FixtureLoadError(str(filepath), f"Invalid JSON syntax: {err}") from err
    except Exception as err:
        raise FixtureLoadError(str(filepath), f"Unexpected read error: {err}") from err


def load_inventory(filepath: str | Path) -> dict[str, InventoryItem]:
    """Load inventory records and index them by SKU.

    Args:
        filepath: Path to inventory.json.

    Returns:
        Mapping of SKU to InventoryItem.

    Raises:
        FixtureLoadError: If file cannot be read or entries are malformed.
    """
    path = Path(filepath)
    raw_data = _read_json(path)
    if not isinstance(raw_data, list):
        raise FixtureLoadError(str(path), "Expected top-level JSON array of inventory items")

    inventory: dict[str, InventoryItem] = {}
    for idx, item in enumerate(raw_data):
        if not isinstance(item, dict):
            raise FixtureLoadError(str(path), f"Item at index {idx} must be an object")
        try:
            sku = str(item["sku"])
            inv_item = InventoryItem(
                sku=sku,
                description=str(item.get("description", "")),
                category=str(item.get("category", "general")),
                on_hand=int(item["on_hand"]),
                reserved=int(item.get("reserved", 0)),
                unit_of_measure=str(item.get("unit_of_measure", "pcs")),
                warehouse=str(item.get("warehouse", "WH-01")),
            )
            inventory[sku] = inv_item
        except KeyError as err:
            raise FixtureLoadError(str(path), f"Missing required field {err} in item {idx}") from err
        except (ValueError, TypeError) as err:
            raise FixtureLoadError(str(path), f"Invalid field value in item {idx}: {err}") from err

    return inventory


def load_bom(filepath: str | Path) -> dict[str, BOMEntry]:
    """Load Bill of Materials entries and index them by assembly ID.

    Args:
        filepath: Path to bom.json.

    Returns:
        Mapping of assembly_id to BOMEntry.

    Raises:
        FixtureLoadError: If file cannot be read or entries are malformed.
    """
    path = Path(filepath)
    raw_data = _read_json(path)
    if not isinstance(raw_data, list):
        raise FixtureLoadError(str(path), "Expected top-level JSON array of BOM entries")

    boms: dict[str, BOMEntry] = {}
    for idx, entry in enumerate(raw_data):
        if not isinstance(entry, dict):
            raise FixtureLoadError(str(path), f"BOM entry at index {idx} must be an object")
        try:
            assembly_id = str(entry["assembly_id"])
            raw_components = entry.get("components", [])
            if not isinstance(raw_components, list):
                raise FixtureLoadError(str(path), f"Components for {assembly_id} must be a list")

            components: list[ComponentRequirement] = []
            for c_idx, comp in enumerate(raw_components):
                if not isinstance(comp, dict):
                    raise FixtureLoadError(
                        str(path), f"Component {c_idx} in assembly {assembly_id} must be an object"
                    )
                components.append(
                    ComponentRequirement(
                        sku=str(comp["sku"]),
                        quantity_per=int(comp["quantity_per"]),
                        reference_designator=str(comp.get("reference_designator", "")),
                    )
                )

            bom_entry = BOMEntry(
                assembly_id=assembly_id,
                assembly_name=str(entry.get("assembly_name", assembly_id)),
                revision=str(entry.get("revision", "rev-A")),
                components=tuple(components),
            )
            boms[assembly_id] = bom_entry
        except KeyError as err:
            raise FixtureLoadError(str(path), f"Missing required field {err} in BOM {idx}") from err
        except (ValueError, TypeError) as err:
            raise FixtureLoadError(str(path), f"Invalid field value in BOM {idx}: {err}") from err

    return boms


def load_demand(filepath: str | Path) -> list[DemandOrder]:
    """Load production demand orders.

    Args:
        filepath: Path to demand.json.

    Returns:
        List of DemandOrder objects.

    Raises:
        FixtureLoadError: If file cannot be read or entries are malformed.
    """
    path = Path(filepath)
    raw_data = _read_json(path)
    if not isinstance(raw_data, list):
        raise FixtureLoadError(str(path), "Expected top-level JSON array of demand orders")

    orders: list[DemandOrder] = []
    for idx, order in enumerate(raw_data):
        if not isinstance(order, dict):
            raise FixtureLoadError(str(path), f"Demand order at index {idx} must be an object")
        try:
            orders.append(
                DemandOrder(
                    order_id=str(order["order_id"]),
                    assembly_id=str(order["assembly_id"]),
                    quantity=int(order["quantity"]),
                    due_date=str(order.get("due_date", "")),
                    priority=str(order.get("priority", "standard")).lower(),
                )
            )
        except KeyError as err:
            raise FixtureLoadError(str(path), f"Missing required field {err} in order {idx}") from err
        except (ValueError, TypeError) as err:
            raise FixtureLoadError(str(path), f"Invalid field value in order {idx}: {err}") from err

    return orders


def load_purchase_orders(filepath: str | Path) -> list[PurchaseOrder]:
    """Load open inbound purchase orders.

    Args:
        filepath: Path to purchase_orders.json.

    Returns:
        List of PurchaseOrder objects.

    Raises:
        FixtureLoadError: If file cannot be read or entries are malformed.
    """
    path = Path(filepath)
    raw_data = _read_json(path)
    if isinstance(raw_data, dict):
        raw_data = [raw_data]
    elif not isinstance(raw_data, list):
        raise FixtureLoadError(str(path), "Expected top-level JSON array or object of purchase orders")

    pos: list[PurchaseOrder] = []
    for idx, po in enumerate(raw_data):
        if not isinstance(po, dict):
            raise FixtureLoadError(str(path), f"Purchase order at index {idx} must be an object")
        try:
            pos.append(
                PurchaseOrder(
                    po_id=str(po["po_id"]),
                    sku=str(po["sku"]),
                    quantity=int(po["quantity"]),
                    supplier_id=str(po["supplier_id"]),
                    supplier_name=str(po.get("supplier_name", "")),
                    expected_delivery=str(po.get("expected_delivery", "")),
                    status=str(po.get("status", "open")),
                    revision=str(po.get("revision", "")),
                )
            )
        except KeyError as err:
            raise FixtureLoadError(str(path), f"Missing required field {err} in PO {idx}") from err
        except (ValueError, TypeError) as err:
            raise FixtureLoadError(str(path), f"Invalid field value in PO {idx}: {err}") from err

    return pos


def load_lockfile(filepath: str | Path, verify_checksum: bool = True) -> Lockfile:
    """Load and validate supply_dependencies.lock file.

    Args:
        filepath: Path to supply_dependencies.lock.
        verify_checksum: Whether to verify entries against lockfile checksum.

    Returns:
        Lockfile domain object.

    Raises:
        FixtureLoadError: If file cannot be read.
        LockfileIntegrityError: If lockfile schema, structure, or checksum is invalid.
    """
    path = Path(filepath)
    raw_data = _read_json(path)
    if not isinstance(raw_data, dict):
        raise LockfileIntegrityError("Expected top-level JSON object in lockfile")

    try:
        lockfile_version = str(raw_data.get("lockfile_version", "1.0"))
        generated_at = str(raw_data.get("generated_at", ""))
        checksum = str(raw_data.get("checksum", ""))
        raw_entries = raw_data.get("entries")

        if not isinstance(raw_entries, dict):
            raise LockfileIntegrityError("'entries' key in lockfile must be a dictionary")

        if verify_checksum:
            if not checksum:
                raise LockfileIntegrityError(
                    "Lockfile checksum is missing or empty while checksum verification is enabled"
                )
            computed = calculate_lockfile_checksum(raw_entries)
            if checksum != computed:
                raise LockfileIntegrityError(
                    f"Lockfile checksum mismatch: expected '{checksum}', calculated '{computed}'"
                )

        entries: dict[str, LockedSupplyEntry] = {}
        for sku, entry_data in raw_entries.items():
            if not isinstance(entry_data, dict):
                raise LockfileIntegrityError(f"Entry for SKU '{sku}' must be a dictionary")

            entries[sku] = LockedSupplyEntry(
                sku=str(sku),
                supplier_id=str(entry_data["supplier_id"]),
                supplier_name=str(entry_data.get("supplier_name", "")),
                locked_revision=str(entry_data.get("locked_revision", "rev-A")),
                unit_cost=float(entry_data.get("unit_cost", 0.0)),
                lead_time_days=int(entry_data.get("lead_time_days", 0)),
                moq=max(1, int(entry_data.get("moq", 1))),
                currency=str(entry_data.get("currency", "USD")),
            )

        return Lockfile(
            lockfile_version=lockfile_version,
            generated_at=generated_at,
            checksum=checksum,
            entries=entries,
        )
    except KeyError as err:
        raise LockfileIntegrityError(f"Missing required key in lockfile: {err}") from err
    except (ValueError, TypeError) as err:
        raise LockfileIntegrityError(f"Invalid value type in lockfile: {err}") from err


def load_all_fixtures(
    erp_dir: str | Path,
    lockfile_path: str | Path,
    verify_checksum: bool = True,
) -> tuple[dict[str, InventoryItem], dict[str, BOMEntry], list[DemandOrder], list[PurchaseOrder], Lockfile]:
    """Load all ERP fixtures and the lockfile in one call.

    Args:
        erp_dir: Directory containing inventory.json, bom.json, demand.json, purchase_orders.json.
        lockfile_path: Path to supply_dependencies.lock.
        verify_checksum: Whether to verify lockfile checksum.

    Returns:
        Tuple of (inventory, boms, demand_orders, purchase_orders, lockfile).
    """
    erp_path = Path(erp_dir)
    inventory = load_inventory(erp_path / "inventory.json")
    boms = load_bom(erp_path / "bom.json")
    demand = load_demand(erp_path / "demand.json")
    pos = load_purchase_orders(erp_path / "purchase_orders.json")
    lockfile = load_lockfile(lockfile_path, verify_checksum=verify_checksum)
    return inventory, boms, demand, pos, lockfile
