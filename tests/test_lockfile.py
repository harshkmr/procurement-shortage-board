"""Unit tests for lockfile compliance validation and enforcement."""

from __future__ import annotations

from pathlib import Path

import pytest

from procurement_board.exceptions import LockfileViolation
from procurement_board.loader import (
    load_all_fixtures,
    load_bom,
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
    Lockfile,
    PurchaseOrder,
    ViolationType,
)


def test_validate_lockfile_compliant(erp_dir: Path, lockfile_path: Path):
    """Test standard fixtures produce zero lockfile violations."""
    _, boms, _, pos, lockfile = load_all_fixtures(erp_dir, lockfile_path)
    violations = validate_lockfile_compliance(
        lockfile=lockfile,
        boms=boms,
        purchase_orders=pos,
    )
    assert len(violations) == 0


def test_validate_unknown_supplier(lockfile_path: Path, bad_fixtures_dir: Path):
    """Test detection of an unauthorized supplier in purchase orders."""
    lockfile = load_lockfile(lockfile_path)
    bad_pos = load_purchase_orders(bad_fixtures_dir / "unknown_supplier.json")

    violations = validate_lockfile_compliance(
        lockfile=lockfile,
        purchase_orders=bad_pos,
    )

    assert len(violations) > 0
    supplier_violations = [v for v in violations if v.violation_type == ViolationType.UNAPPROVED_SUPPLIER]
    assert len(supplier_violations) >= 1
    v = supplier_violations[0]
    assert v.sku == "MCU-3201"
    assert v.expected == "SUP-001"
    assert v.actual == "SUP-999"


def test_validate_unregistered_sku(erp_dir: Path, bad_fixtures_dir: Path):
    """Test detection of components present in BOM but missing from lockfile."""
    boms = load_bom(erp_dir / "bom.json")
    incomplete_lock = load_lockfile(bad_fixtures_dir / "missing_sku_lock.json")

    violations = validate_lockfile_compliance(
        lockfile=incomplete_lock,
        boms=boms,
    )

    unregistered = [v for v in violations if v.violation_type == ViolationType.UNREGISTERED_SKU]
    assert len(unregistered) >= 1
    unregistered_skus = {v.sku for v in unregistered}
    # missing_sku_lock is missing SENS-7701, PWR-4401, or CON-3310
    assert any(s in unregistered_skus for s in ["SENS-7701", "PWR-4401", "CON-3310"])


def test_validate_revision_mismatch(sample_lockfile: Lockfile):
    """Test detection of revision mismatch between BOM requirement and locked revision."""
    # Create BOM requirement with revision 'rev-C', while locked revision is 'rev-B'
    comp = ComponentRequirement(sku="MCU-3201", quantity_per=2, reference_designator="U1")
    # attach revision attribute to comp
    object.__setattr__(comp, "revision", "rev-C") if hasattr(comp, "__dict__") else None

    # Test via subclass or dynamic object
    class BOMCompWithRev:
        sku = "MCU-3201"
        quantity_per = 2
        reference_designator = "U1"
        revision = "rev-C"

    bom = BOMEntry(
        assembly_id="ASSY-TEST",
        assembly_name="Test Assy",
        revision="rev-1",
        components=(BOMCompWithRev(),),  # type: ignore
    )

    violations = validate_lockfile_compliance(
        lockfile=sample_lockfile,
        boms={"ASSY-TEST": bom},
    )

    rev_violations = [v for v in violations if v.violation_type == ViolationType.REVISION_MISMATCH]
    assert len(rev_violations) == 1
    assert rev_violations[0].sku == "MCU-3201"
    assert rev_violations[0].expected == "rev-B"
    assert rev_violations[0].actual == "rev-C"


def test_enforce_strict_compliance_raises(sample_lockfile: Lockfile, bad_fixtures_dir: Path):
    """Test enforce_strict_compliance raises LockfileViolation when violations exist."""
    bad_pos = load_purchase_orders(bad_fixtures_dir / "unknown_supplier.json")
    violations = validate_lockfile_compliance(
        lockfile=sample_lockfile,
        purchase_orders=bad_pos,
    )
    assert len(violations) > 0

    with pytest.raises(LockfileViolation) as exc_info:
        enforce_strict_compliance(violations)

    assert "Lockfile violation for SKU 'MCU-3201'" in str(exc_info.value)
    assert exc_info.value.sku == "MCU-3201"
    assert exc_info.value.violation_type == ViolationType.UNAPPROVED_SUPPLIER.value


def test_enforce_strict_compliance_clean_noop():
    """Test enforce_strict_compliance does nothing when violations tuple is empty."""
    enforce_strict_compliance(())
