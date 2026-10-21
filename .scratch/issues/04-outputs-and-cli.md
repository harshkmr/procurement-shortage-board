# 04 — Summary generator, PNG renderer, and CLI with tests

**What to build:** The output layer — deterministic JSON summary generation, ImageMagick/Pillow contact sheet renderer with PNG tEXt metadata embedding, CLI entry point with all flags, and end-to-end tests.

**Blocked by:** 03-core-engine

**Status:** ✅ done

- [x] `src/procurement_board/summary.py` — deterministic JSON summary builder
- [x] `src/procurement_board/png_metadata.py` — pure Python PNG chunk reader/writer
- [x] `src/procurement_board/renderer.py` — Pillow/ImageMagick contact sheet generator
- [x] `src/procurement_board/cli.py` — CLI with argparse (all flags)
- [x] `tests/test_summary.py` — summary determinism and schema tests
- [x] `tests/test_png_metadata.py` — PNG chunk read/write tests
- [x] `tests/test_renderer.py` — board generation and metadata tests
- [x] `tests/test_cli.py` — CLI argument, exit code, and output tests
- [x] `tests/test_golden.py` — end-to-end golden comparison
- [x] Full test suite passes: `python -m pytest tests/ -v`
