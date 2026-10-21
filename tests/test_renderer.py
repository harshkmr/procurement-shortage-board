"""Unit tests for the visual shortage board contact sheet renderer."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from procurement_board.calculator import compute_shortages
from procurement_board.models import RiskTier
from procurement_board.png_metadata import PNG_SIGNATURE, extract_png_metadata
from procurement_board.renderer import (
    filter_items_by_threshold,
    find_magick_executable,
    render_shortage_board_image,
)


def test_filter_items_by_threshold(sample_dataset):
    """Test filtering shortage items by risk tier threshold."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    critical_only = filter_items_by_threshold(items, "CRITICAL")
    assert all(it.risk_tier == RiskTier.CRITICAL for it in critical_only)
    assert len(critical_only) == 5

    high_threshold = filter_items_by_threshold(items, "HIGH")
    assert all(it.risk_tier in (RiskTier.CRITICAL, RiskTier.HIGH) for it in high_threshold)
    assert len(high_threshold) == 8

    all_items = filter_items_by_threshold(items, "ALL")
    assert all(it.net_shortage > 0 for it in all_items)
    assert len(all_items) == 8


def test_render_shortage_board_image_creates_valid_png(tmp_path: Path, sample_dataset):
    """Test that rendering produces a valid, viewable PNG image."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    out_png = tmp_path / "board.png"
    result_path = render_shortage_board_image(
        items=items,
        output_path=out_png,
        lockfile_checksum=lockfile.checksum,
        timestamp="2024-11-01T00:00:00Z",
        risk_threshold="HIGH",
    )

    assert result_path.is_file()
    assert result_path.stat().st_size > 1000

    # Verify PNG signature
    raw_bytes = result_path.read_bytes()
    assert raw_bytes.startswith(PNG_SIGNATURE)

    # Verify Pillow can open and dimensions match 1200 px width
    with Image.open(result_path) as im:
        assert im.format == "PNG"
        assert im.size[0] == 1200
        assert im.size[1] > 300


def test_render_shortage_board_embedded_metadata(tmp_path: Path, sample_dataset):
    """Test that generated PNG contains embedded audit metadata chunks."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    out_png = tmp_path / "board_meta.png"
    render_shortage_board_image(
        items=items,
        output_path=out_png,
        lockfile_checksum=lockfile.checksum,
        timestamp="2024-11-01T15:30:00Z",
        risk_threshold="CRITICAL",
    )

    meta = extract_png_metadata(out_png)
    assert meta.get("Title") == "Procurement Shortage Board"
    assert meta.get("Generated-At") == "2024-11-01T15:30:00Z"
    assert meta.get("Lockfile-Checksum") == lockfile.checksum
    assert meta.get("Risk-Threshold") == "CRITICAL"
    assert meta.get("High-Risk-Count") == "5"


def test_render_shortage_board_empty_state(tmp_path: Path, sample_dataset):
    """Test rendering when no items exceed the threshold (All Clear)."""
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    # Filter items to only zero shortage
    zero_shortage = [it for it in items if it.net_shortage == 0]

    out_png = tmp_path / "all_clear.png"
    render_shortage_board_image(
        items=zero_shortage,
        output_path=out_png,
        lockfile_checksum=lockfile.checksum,
        timestamp="2024-11-01T00:00:00Z",
        risk_threshold="HIGH",
    )

    assert out_png.is_file()
    meta = extract_png_metadata(out_png)
    assert meta.get("High-Risk-Count") == "0"


def test_find_magick_executable():
    """Test magick executable discovery helper."""
    # Custom non-existent path returns None
    assert find_magick_executable("/nonexistent/path/to/magick") is None
