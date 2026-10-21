# 01 — Project scaffold and domain models

**What to build:** Initialize the project structure with `pyproject.toml`, directory layout, domain models, and exceptions so that `pip install -e ".[dev]"` succeeds and `import procurement_board` works with all model types available.

**Blocked by:** None — can start immediately.

**Status:** ✅ done

- [x] `pyproject.toml` with build config, pytest config, and CLI entry point
- [x] `src/procurement_board/__init__.py` with version
- [x] `src/procurement_board/__main__.py` entry point
- [x] `src/procurement_board/models.py` with all frozen dataclasses and enums
- [x] `src/procurement_board/exceptions.py` with domain exceptions
- [x] `CODING_STANDARDS.md` and `README.md`
- [x] `pip install -e ".[dev]"` succeeds
