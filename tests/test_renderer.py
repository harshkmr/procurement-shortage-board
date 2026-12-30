"""Unit tests for the visual shortage board contact sheet renderer."""

from __future__ import annotations

from pathlib import Path

import pytest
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


def test_find_magick_executable_env_vars(tmp_path: Path, monkeypatch):
    """Test discovery via MAGICK_BINARY and MAGICK_HOME environment variables."""
    fake_bin = tmp_path / "fake_magick.exe"
    fake_bin.touch()

    monkeypatch.setenv("MAGICK_BINARY", str(fake_bin))
    assert find_magick_executable() == str(fake_bin)

    monkeypatch.delenv("MAGICK_BINARY")
    monkeypatch.setenv("MAGICK_HOME", str(tmp_path))
    monkeypatch.setattr("procurement_board.renderer.Path.is_file", lambda self: True)
    assert find_magick_executable() is not None


def test_render_with_imagemagick_mock_success(tmp_path: Path, sample_dataset, monkeypatch):
    """Test ImageMagick rendering engine invocation with mocked subprocess."""
    from procurement_board.renderer import render_shortage_board_image
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    out_png = tmp_path / "im_board.png"

    def mock_subprocess_run(cmd, capture_output, check):
        # Last argument of cmd is output file
        target_path = Path(cmd[-1])
        # Write minimal valid PNG
        from PIL import Image
        img = Image.new("RGB", (100, 100), color="red")
        img.save(target_path, format="PNG")

        class MockCompletedProcess:
            returncode = 0
            stdout = b""
            stderr = b""

        return MockCompletedProcess()

    monkeypatch.setattr("procurement_board.renderer.find_magick_executable", lambda custom_path=None: "magick")
    monkeypatch.setattr("subprocess.run", mock_subprocess_run)

    res = render_shortage_board_image(
        items=items,
        output_path=out_png,
        lockfile_checksum=lockfile.checksum,
        engine="imagemagick",
    )
    assert res.is_file()
    assert res.stat().st_size > 0


def test_render_with_imagemagick_mock_failure(tmp_path: Path, sample_dataset, monkeypatch):
    """Test ImageMagick failure handling when engine is imagemagick."""
    from procurement_board.exceptions import RendererError
    from procurement_board.renderer import render_shortage_board_image
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    def mock_subprocess_fail(cmd, capture_output, check):
        class MockFailedProcess:
            returncode = 1
            stdout = b""
            stderr = b"Command failed"

        return MockFailedProcess()

    monkeypatch.setattr("procurement_board.renderer.find_magick_executable", lambda custom_path=None: "magick")
    monkeypatch.setattr("subprocess.run", mock_subprocess_fail)

    with pytest.raises(RendererError, match="ImageMagick command failed"):
        render_shortage_board_image(
            items=items,
            output_path=tmp_path / "fail.png",
            engine="imagemagick",
        )


def test_render_engine_imagemagick_missing_binary(tmp_path: Path, sample_dataset, monkeypatch):
    """Test requesting engine='imagemagick' when binary not found raises RendererError."""
    from procurement_board.exceptions import RendererError
    from procurement_board.renderer import render_shortage_board_image
    inv, boms, demand, pos, lockfile = sample_dataset
    items = compute_shortages(inv, boms, demand, pos, lockfile)

    monkeypatch.setattr("procurement_board.renderer.find_magick_executable", lambda custom_path=None: None)

    with pytest.raises(RendererError, match="ImageMagick engine requested but 'magick' executable not found"):
        render_shortage_board_image(
            items=items,
            output_path=tmp_path / "fail.png",
            engine="imagemagick",
        )


def test_escape_magick_text():
    """Test ImageMagick -annotate text escaping for @, %, and backslashes."""
    from procurement_board.renderer import _escape_magick_text

    assert _escape_magick_text("@/etc/passwd") == r"\@/etc/passwd"
    assert _escape_magick_text("@secret.txt") == r"\@secret.txt"
    assert _escape_magick_text("100% pure") == "100%% pure"
    assert _escape_magick_text(r"C:\path\file") == r"C:\\path\\file"
    assert _escape_magick_text("normal text") == "normal text"
