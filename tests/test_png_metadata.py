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


def test_itxt_chunk_uncompressed_and_compressed(minimal_png_bytes: bytes):
    """Test creating and extracting uncompressed and compressed iTXt chunks."""
    from procurement_board.png_metadata import create_itxt_chunk

    itxt_plain = create_itxt_chunk("PlainText", "Hello World!", compressed=False)
    itxt_comp = create_itxt_chunk("CompressedText", "A" * 500, compressed=True)

    chunks = read_png_chunks(minimal_png_bytes)
    # Assemble with both iTXt chunks
    parts = [PNG_SIGNATURE]
    for c in chunks:
        if c.chunk_type == b"IEND":
            parts.append(itxt_plain.to_bytes())
            parts.append(itxt_comp.to_bytes())
        parts.append(c.to_bytes())

    reconstructed = b"".join(parts)
    meta = extract_png_metadata(reconstructed)

    assert meta["PlainText"] == "Hello World!"
    assert meta["CompressedText"] == "A" * 500


def test_png_chunk_invalid_type_length():
    """Test PNGChunk constructor rejects chunk type not 4 bytes."""
    with pytest.raises(ValueError, match="Chunk type must be exactly 4 bytes"):
        PNGChunk(b"BAD", b"")


def test_read_png_truncated_chunks():
    """Test reading truncated PNG byte streams raises ValueError."""
    # Truncate length
    with pytest.raises(ValueError, match="Truncated PNG"):
        read_png_chunks(PNG_SIGNATURE + b"\x00\x00\x00\x10IHDR\x00")


def test_create_text_chunk_validation():
    """Test empty or null-containing tEXt keywords raise ValueError."""
    with pytest.raises(ValueError, match="must not be empty"):
        create_text_chunk("", "value")
    with pytest.raises(ValueError, match="null bytes"):
        create_text_chunk("bad\x00key", "value")


def test_inject_png_metadata_deduplicates_keys(minimal_png_bytes: bytes):
    """Test injecting metadata replaces existing tEXt chunks with matching keys."""
    first = inject_png_metadata(minimal_png_bytes, {"Title": "Old", "Keep": "Yes"})
    second = inject_png_metadata(first, {"Title": "New"})

    chunks = read_png_chunks(second)
    text_chunks = [c for c in chunks if c.chunk_type == b"tEXt"]
    assert len(text_chunks) == 2

    meta = extract_png_metadata(second)
    assert meta["Title"] == "New"
    assert meta["Keep"] == "Yes"


def test_corrupt_compressed_itxt_raises(minimal_png_bytes: bytes):
    """Test corrupt zlib payload in compressed iTXt raises ValueError."""
    bad_itxt = PNGChunk(b"iTXt", b"Key\x00\x01\x00\x00\x00not-valid-zlib")
    chunks = read_png_chunks(minimal_png_bytes)
    parts = [PNG_SIGNATURE]
    for c in chunks:
        if c.chunk_type == b"IEND":
            parts.append(bad_itxt.to_bytes())
        parts.append(c.to_bytes())
    with pytest.raises(ValueError, match="Failed to decompress iTXt chunk"):
        extract_png_metadata(b"".join(parts))
