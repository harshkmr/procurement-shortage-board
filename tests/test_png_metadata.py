"""Unit tests for pure-Python PNG chunk reading, CRC verification, and metadata embedding."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from procurement_board.png_metadata import (
    PNG_SIGNATURE,
    PNGChunk,
    create_text_chunk,
    extract_png_metadata,
    inject_png_metadata,
    read_png_chunks,
)


@pytest.fixture
def minimal_png_bytes() -> bytes:
    """Generate minimal valid 10x10 PNG bytes using Pillow."""
    img = Image.new("RGB", (10, 10), color="blue")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_png_signature(minimal_png_bytes: bytes):
    """Test standard 8-byte PNG header signature."""
    assert minimal_png_bytes.startswith(PNG_SIGNATURE)


def test_read_png_chunks_valid(minimal_png_bytes: bytes):
    """Test reading valid PNG chunks from bytes."""
    chunks = read_png_chunks(minimal_png_bytes)
    assert len(chunks) >= 3  # At least IHDR, IDAT, IEND
    types = [c.chunk_type for c in chunks]
    assert types[0] == b"IHDR"
    assert types[-1] == b"IEND"


def test_read_png_chunks_invalid_signature():
    """Test that bytes without PNG signature raise ValueError."""
    with pytest.raises(ValueError, match="missing standard 8-byte PNG signature"):
        read_png_chunks(b"NOT_A_PNG_FILE_DATA")


def test_read_png_chunks_crc_mismatch(minimal_png_bytes: bytes):
    """Test corrupted CRC raises ValueError."""
    # Tamper with CRC of IHDR chunk (typically bytes 29-32)
    corrupted = bytearray(minimal_png_bytes)
    corrupted[30] ^= 0xFF  # flip bits in CRC
    with pytest.raises(ValueError, match="CRC mismatch"):
        read_png_chunks(bytes(corrupted))


def test_create_and_extract_text_chunk():
    """Test creating and extracting tEXt chunks."""
    chunk = create_text_chunk("TestKey", "TestValue123")
    assert chunk.chunk_type == b"tEXt"
    assert chunk.data == b"TestKey\x00TestValue123"
    assert chunk.length == len(b"TestKey\x00TestValue123")


def test_inject_and_extract_metadata(minimal_png_bytes: bytes):
    """Test injecting metadata into PNG and extracting it back."""
    meta_to_inject = {
        "Title": "Procurement Shortage Board",
        "Author": "Automated Pipeline",
        "LockfileChecksum": "sha256:1234567890abcdef",
        "ItemCount": "42",
    }

    modified_png = inject_png_metadata(minimal_png_bytes, meta_to_inject)

    assert modified_png.startswith(PNG_SIGNATURE)
    extracted = extract_png_metadata(modified_png)

    for k, v in meta_to_inject.items():
        assert k in extracted
        assert extracted[k] == v


def test_extract_png_metadata_from_file(tmp_path: Path, minimal_png_bytes: bytes):
    """Test extracting metadata directly from a file path."""
    meta = {"CustomField": "CustomValue"}
    png_with_meta = inject_png_metadata(minimal_png_bytes, meta)

    file_path = tmp_path / "test_image.png"
    file_path.write_bytes(png_with_meta)

    extracted = extract_png_metadata(file_path)
    assert extracted.get("CustomField") == "CustomValue"
