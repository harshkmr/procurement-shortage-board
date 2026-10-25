# Coding Standards

This document defines the coding standards for the Procurement Shortage Board project. All contributors must follow these rules.

---

## Python Version & Type Annotations

- **Python 3.12+** is the minimum supported version.
- **All** function signatures must include complete type annotations for every parameter and the return type. Avoid `Any`.
- Use `|` union syntax (e.g., `str | None`) instead of `Optional[str]`.
- Use built-in generic types (`list[str]`, `dict[str, int]`) instead of `typing.List`, `typing.Dict`.
- Module-level constants must be type-annotated.

```python
# Good
def calculate_shortage(on_hand: int, demand: int) -> int:
    """Return the shortage quantity (always >= 0)."""
    return max(0, demand - on_hand)

# Bad - missing annotations
def calculate_shortage(on_hand, demand):
    return max(0, demand - on_hand)
```

---

## Determinism Requirements

Every output of this project must be fully deterministic given the same inputs:

- **Sorted outputs**: All lists, tables, and rendered rows must be sorted by a stable, documented key.
- **Stable ordering**: Never rely on dictionary insertion order for output correctness - always sort explicitly.
- **No randomness**: No calls to `random`, `uuid4`, `secrets`, or non-deterministic generators.
- **Timestamps**: Accept timestamps as parameters with defaults only at the CLI boundary.
- **Numerical precision**: Round consistently to 2 decimal places for financial calculations.

---

## Domain Models

- Domain entities must be represented using Python `dataclasses` with `frozen=True` for immutability.
- Use `enum.Enum` for categorical values (risk tiers, violation types).
- Enum members must have an explicit value and deterministic ordering.

```python
import enum

class RiskTier(enum.Enum):
    """Procurement risk tiers, ordered from most to least severe."""
    CRITICAL = 4
    HIGH = 3
    MEDIUM = 2
    LOW = 1
```

---

## Network Isolation

- Modules must operate strictly offline.
- No HTTP requests, socket connections, or external network calls.
- All data is read from local fixture exports on disk.

---

## Docstrings

- All public functions, classes, and methods must have descriptive docstrings following Google style.
- Include parameters, return types, and exceptions raised.

```python
def assess_risk(shortage_qty: int, demand_qty: int, lead_time_days: int) -> RiskTier:
    """Assess the procurement risk tier for a component.

    Args:
        shortage_qty: Net shortage quantity.
        demand_qty: Gross required quantity.
        lead_time_days: Supplier delivery lead time in calendar days.

    Returns:
        RiskTier classification based on severity and lead time.
    """
```

---

## Testing Standards

- Tests verify behavior through public interfaces rather than private implementation details.
- Avoid mocking domain calculation logic - only mock external process boundaries (such as ImageMagick CLI invocation).
- Test file names mirror source modules: `src/procurement_board/models.py` -> `tests/test_models.py`.
- Tests must execute deterministically without network access.

---

## Risk Tier Ordering

The canonical ordering of risk tiers from most to least severe:

1. **CRITICAL** - Immediate production stoppage risk
2. **HIGH** - Near-term shortage expected
3. **MEDIUM** - Potential shortage under stress
4. **LOW** - Adequate stock levels

---

## Code Formatting

- Line length: 100 characters max.
- Imports: standard library -> third-party -> local, separated by blank lines.
- Prefer composition over deep inheritance.
- Use `pathlib.Path` for filesystem operations.
