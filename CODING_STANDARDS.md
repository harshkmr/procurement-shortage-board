# Coding Standards

This document defines the mandatory coding standards for the Procurement Shortage Board project. All contributors and automated agents **must** follow these rules.

---

## Python Version & Type Annotations

- **Python 3.12+** is the minimum supported version.
- **All** function signatures must include complete type annotations for every parameter and the return type. No `Any` unless absolutely unavoidable and documented.
- Use `|` union syntax (e.g., `str | None`) instead of `Optional[str]`.
- Use built-in generic types (`list[str]`, `dict[str, int]`) instead of `typing.List`, `typing.Dict`.
- Module-level constants must be annotated.

```python
# ✅ Good
def calculate_shortage(on_hand: int, demand: int) -> int:
    """Return the shortage quantity (always >= 0)."""
    return max(0, demand - on_hand)

# ❌ Bad — missing annotations
def calculate_shortage(on_hand, demand):
    return max(0, demand - on_hand)
```

---

## Determinism Requirements

Every output of this project must be **fully deterministic** given the same inputs:

- **Sorted outputs**: All lists, tables, and rendered rows must be sorted by a stable, documented key (e.g., part number ascending, then supplier name ascending).
- **Stable ordering**: Never rely on `dict` insertion order for output correctness — always sort explicitly.
- **No randomness**: No calls to `random`, `uuid4`, `secrets`, or any non-deterministic source. UUIDs, if needed, must be derived deterministically from input data.
- **Timestamps**: When a timestamp is needed, accept it as a parameter with a default of `datetime.now()` only at the CLI boundary. All internal functions must receive the timestamp explicitly.
- **Floating-point**: Use `Decimal` for currency or round consistently. Never compare floats with `==`.

---

## Domain Models

- **All domain objects** must be Python `dataclasses` (preferred) or Pydantic `BaseModel` classes. No raw dicts or tuples for domain data.
- Models must be **immutable** where possible (`frozen=True` for dataclasses).
- Use `enum.Enum` for all categorical values (risk tiers, statuses, etc.).
- Enum members must have an explicit `value` and a deterministic sort order.

```python
from enum import Enum

class RiskTier(Enum):
    """Procurement risk tiers, ordered from most to least severe."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
```

**Risk tier ordering** (most severe first): `CRITICAL > HIGH > MEDIUM > LOW`.

---

## No Network Access

- **No module** may perform any network I/O — no HTTP requests, no socket connections, no DNS lookups.
- All data comes from local CSV/JSON files on disk.
- Tests must never touch the network.

---

## Docstrings

- **All public functions, methods, and classes** must have a docstring.
- Use Google-style docstrings.
- Docstrings must describe *what* the function does, its parameters, return value, and any exceptions raised.

```python
def assess_risk(shortage_pct: Decimal, lead_time_days: int) -> RiskTier:
    """Assess the procurement risk tier for a part.

    Args:
        shortage_pct: Shortage as a percentage of demand (0-100).
        lead_time_days: Supplier lead time in calendar days.

    Returns:
        The computed RiskTier based on shortage severity and lead time.

    Raises:
        ValueError: If shortage_pct is negative.
    """
```

---

## Testing Philosophy

- Tests verify **behavior through public interfaces**, not internal implementation details.
- Do **not** test private functions (those prefixed with `_`) directly.
- Do **not** mock domain logic — only mock external boundaries (filesystem, subprocess calls to ImageMagick).
- Use `pytest` fixtures for shared test data.
- Test file names mirror source modules: `src/procurement_board/models.py` → `tests/test_models.py`.
- Every test must be deterministic and repeatable — no flaky tests.

---

## Numerical Precision

- **All currency values** must be represented with exactly **2 decimal places**.
- Use `Decimal` from the `decimal` module for currency arithmetic, or `round(value, 2)` when `Decimal` is overkill.
- Percentages in output must also be rounded to 2 decimal places.

```python
from decimal import Decimal, ROUND_HALF_UP

unit_price = Decimal("12.50")
total = (unit_price * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
```

---

## Risk Tier Enum Ordering

The canonical ordering of risk tiers from most to least severe is:

1. **CRITICAL** — Immediate production stoppage risk
2. **HIGH** — Near-term shortage expected
3. **MEDIUM** — Potential shortage under stress
4. **LOW** — Adequate stock levels

All sorting, filtering, and display must respect this ordering. When sorting "most severe first," CRITICAL comes before HIGH, which comes before MEDIUM, which comes before LOW.

---

## General Code Style

- Line length: 99 characters max.
- Imports: standard library → third-party → local, separated by blank lines. Use `isort`-compatible ordering.
- No wildcard imports (`from module import *`).
- Prefer composition over inheritance.
- Functions should do one thing. If a function exceeds ~30 lines, consider splitting it.
- Use `pathlib.Path` instead of `os.path` for all filesystem operations.
