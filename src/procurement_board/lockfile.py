"""Supply dependencies lockfile validation and enforcement."""

from __future__ import annotations

from typing import Iterable

from procurement_board.exceptions import LockfileViolation
from procurement_board.models import (
    BOMEntry,
    LockViolationRecord,
    Lockfile,
    PurchaseOrder,
    ViolationType,
)


def validate_lockfile_compliance(
    lockfile: Lockfile,
    boms: dict[str, BOMEntry] | None = None,
    purchase_orders: Iterable[PurchaseOrder] | None = None,
    required_skus: set[str] | None = None,
) -> tuple[LockViolationRecord, ...]:
    """Validate that components, POs, and BOM requirements comply with the lockfile.

    Checks:
    1. All required SKUs (or BOM component SKUs) exist in the lockfile.
    2. Inbound purchase orders use the locked supplier_id.
    3. Any assembly/component revision requirements match the locked revision.

    Args:
        lockfile: The loaded supply_dependencies.lock.
        boms: Optional dictionary of BOM entries.
        purchase_orders: Optional iterable of purchase orders to check.
        required_skus: Optional set of SKUs that must be present in the lockfile.

    Returns:
        Tuple of LockViolationRecord for all detected non-compliances.
    """
    violations: list[LockViolationRecord] = []
    locked_skus = lockfile.entries

    # 1. Check required SKUs
    skus_to_check: set[str] = set()
    if required_skus:
        skus_to_check.update(required_skus)
    if boms:
        for bom in boms.values():
            for comp in bom.components:
                skus_to_check.add(comp.sku)

    for sku in sorted(skus_to_check):
        if sku not in locked_skus:
            violations.append(
                LockViolationRecord(
                    sku=sku,
                    violation_type=ViolationType.UNREGISTERED_SKU,
                    expected=f"Present in lockfile (version {lockfile.lockfile_version})",
                    actual="Missing from lockfile entries",
                    details=f"Component '{sku}' is required for production but not locked in supply_dependencies.lock",
                )
            )

    # 2. Check Purchase Orders for supplier and revision compliance
    if purchase_orders:
        for po in sorted(purchase_orders, key=lambda p: (p.po_id, p.sku)):
            if po.sku in locked_skus:
                locked_entry = locked_skus[po.sku]
                if po.supplier_id != locked_entry.supplier_id:
                    violations.append(
                        LockViolationRecord(
                            sku=po.sku,
                            violation_type=ViolationType.UNAPPROVED_SUPPLIER,
                            expected=locked_entry.supplier_id,
                            actual=po.supplier_id,
                            details=(
                                f"PO '{po.po_id}' specifies supplier '{po.supplier_id}' ({po.supplier_name}), "
                                f"but locked supplier is '{locked_entry.supplier_id}' ({locked_entry.supplier_name})"
                            ),
                        )
                    )
                if po.revision and po.revision != locked_entry.locked_revision:
                    violations.append(
                        LockViolationRecord(
                            sku=po.sku,
                            violation_type=ViolationType.REVISION_MISMATCH,
                            expected=locked_entry.locked_revision,
                            actual=po.revision,
                            details=(
                                f"PO '{po.po_id}' specifies revision '{po.revision}', "
                                f"but locked revision is '{locked_entry.locked_revision}'"
                            ),
                        )
                    )

    # 3. Check BOM component revisions if applicable
    if boms:
        for bom in sorted(boms.values(), key=lambda b: b.assembly_id):
            for comp in bom.components:
                # If BOM or requirement has a revision attached or assembly revision mismatch
                if comp.sku in locked_skus:
                    locked_entry = locked_skus[comp.sku]
                    # Check if BOM entry has revision attribute or if comp specifies one
                    comp_rev = getattr(comp, "revision", None)
                    if comp_rev and comp_rev != locked_entry.locked_revision:
                        violations.append(
                            LockViolationRecord(
                                sku=comp.sku,
                                violation_type=ViolationType.REVISION_MISMATCH,
                                expected=locked_entry.locked_revision,
                                actual=comp_rev,
                                details=(
                                    f"BOM '{bom.assembly_id}' requires revision '{comp_rev}', "
                                    f"but locked revision is '{locked_entry.locked_revision}'"
                                ),
                            )
                        )

    return tuple(violations)


def enforce_strict_compliance(violations: tuple[LockViolationRecord, ...]) -> None:
    """Raise a LockfileViolation exception if any violation records are present.

    Args:
        violations: Tuple of LockViolationRecord objects.

    Raises:
        LockfileViolation: If one or more violations exist.
    """
    if not violations:
        return

    first = violations[0]
    total = len(violations)
    msg = (
        f"Found {total} lockfile violation(s). First violation: "
        f"SKU '{first.sku}' [{first.violation_type.value}] - {first.details}"
    )
    raise LockfileViolation(
        sku=first.sku,
        violation_type=first.violation_type.value,
        details=msg,
    )
