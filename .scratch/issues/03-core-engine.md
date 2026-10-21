# 03 — Fixture loader, lockfile validator, and shortage calculator with tests

**What to build:** The core engine — loading ERP fixtures, enforcing lockfile constraints, calculating shortages with MOQ rounding and risk scoring. With full unit tests verifying math, violations, and edge cases.

**Blocked by:** 01-project-scaffold, 02-erp-fixtures

**Status:** ✅ done

- [x] `src/procurement_board/loader.py` — JSON fixture loader with validation
- [x] `src/procurement_board/lockfile.py` — lockfile parser and violation detector
- [x] `src/procurement_board/calculator.py` — shortage math, MOQ batching, risk scoring
- [x] `tests/conftest.py` — shared test fixtures
- [x] `tests/test_loader.py` — fixture loading and schema validation tests
- [x] `tests/test_lockfile.py` — lockfile enforcement and violation detection tests
- [x] `tests/test_calculator.py` — shortage math, MOQ rounding, risk scoring tests
- [x] All tests pass with `python -m pytest tests/test_loader.py tests/test_lockfile.py tests/test_calculator.py -v`
