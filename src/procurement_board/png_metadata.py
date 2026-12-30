"""Pure-Python PNG chunk parser and metadata reader/writer.

Compliant with RFC-2083 (PNG: Portable Network Graphics Specification).
Operates strictly in memory on byte streams without external dependencies.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import BinaryIO

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PNGChunk:
    """Represents a single chunk in a PNG datastream."""

    def __init__(self, chunk_type: bytes, data: bytes) -> None:
        if len(chunk_type) != 4:
            raise ValueError(f"Chunk type must be exactly 4 bytes, got {chunk_type!r}")
        self.chunk_type = chunk_type
        self.data = data

    @property
    def length(self) -> int:
        return len(self.data)

    @property
    def crc(self) -> int:
        """Calculate CRC32 over chunk_type + data."""
        return zlib.crc32(self.chunk_type + self.data) & 0xFFFFFFFF

    def to_bytes(self) -> bytes:
        """Serialize chunk to raw PNG bytes (length + type + data + crc)."""
        header = struct.pack(">I4s", self.length, self.chunk_type)
        crc_bytes = struct.pack(">I", self.crc)
        return header + self.data + crc_bytes


def read_png_chunks(stream_or_bytes: bytes | BinaryIO | str | Path) -> list[PNGChunk]:
    """Read all chunks from a PNG file or byte stream.

    Args:
        stream_or_bytes: Bytes, file-like object, or filepath.

    Returns:
        List of PNGChunk objects in stream order.

    Raises:
        ValueError: If file is not a valid PNG.
    """
    if isinstance(stream_or_bytes, (str, Path)):
        with open(stream_or_bytes, "rb") as f:
            raw_bytes = f.read()
    elif isinstance(stream_or_bytes, bytes):
        raw_bytes = stream_or_bytes
    else:
        raw_bytes = stream_or_bytes.read()

    if not raw_bytes.startswith(PNG_SIGNATURE):
        raise ValueError("Invalid PNG: missing standard 8-byte PNG signature")

    chunks: list[PNGChunk] = []
    offset = len(PNG_SIGNATURE)
    total_len = len(raw_bytes)

    while offset < total_len:
        if offset + 8 > total_len:
            break
        length, chunk_type = struct.unpack(">I4s", raw_bytes[offset : offset + 8])
        offset += 8

        data_end = offset + length
        if data_end > total_len:
            raise ValueError(f"Truncated PNG: chunk {chunk_type!r} requires {length} bytes")
        chunk_data = raw_bytes[offset:data_end]
        offset = data_end

        if offset + 4 > total_len:
            raise ValueError(f"Truncated PNG: missing CRC for chunk {chunk_type!r}")
        expected_crc = struct.unpack(">I", raw_bytes[offset : offset + 4])[0]
        offset += 4

        actual_crc = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise ValueError(
                f"CRC mismatch in chunk {chunk_type!r}: expected {expected_crc:#010x}, calculated {actual_crc:#010x}"
            )

        chunks.append(PNGChunk(chunk_type=chunk_type, data=chunk_data))
        if chunk_type == b"IEND":
            break

    return chunks


def extract_png_metadata(stream_or_bytes: bytes | BinaryIO | str | Path) -> dict[str, str]:
    """Extract all text metadata key-value pairs from a PNG.

    Supports standard 'tEXt' and 'iTXt' chunks.

    Args:
        stream_or_bytes: PNG bytes or path.

    Returns:
        Dictionary mapping metadata keyword to text value.
    """
    chunks = read_png_chunks(stream_or_bytes)
    metadata: dict[str, str] = {}

    for chunk in chunks:
        if chunk.chunk_type == b"tEXt":
            # Keyword (null-terminated ISO-8859-1) + text
            parts = chunk.data.split(b"\x00", 1)
            if len(parts) == 2:
                key = parts[0].decode("latin-1", errors="replace")
                val = parts[1].decode("latin-1", errors="replace")
                metadata[key] = val
        elif chunk.chunk_type == b"iTXt":
            # Keyword\0 + comp_flag(1) + comp_method(1) + lang_tag\0 + trans_key\0 + text
            parts = chunk.data.split(b"\x00", 1)
            if len(parts) == 2:
                key = parts[0].decode("utf-8", errors="replace")
                remainder = parts[1]
                if len(remainder) >= 2:
                    comp_flag = remainder[0]
                    # skip comp_flag and comp_method
                    subparts = remainder[2:].split(b"\x00", 2)
                    if len(subparts) == 3:
                        text_bytes = subparts[2]
                        if comp_flag == 1:
                            try:
                                text_bytes = zlib.decompress(text_bytes)
                            except zlib.error as err:
                                raise ValueError(
                                    f"Failed to decompress iTXt chunk '{key}': {err}"
                                ) from err
                        val = text_bytes.decode("utf-8", errors="replace")
                        metadata[key] = val

    return metadata


def create_text_chunk(keyword: str, text: str) -> PNGChunk:
    """Create a standard RFC-2083 tEXt chunk.

    Args:
        keyword: String keyword (1-79 chars, no null bytes).
        text: Text value string.

    Returns:
        PNGChunk with type b'tEXt'.

    Raises:
        ValueError: If keyword is empty or contains null bytes.
    """
    if not keyword:
        raise ValueError("PNG tEXt keyword must not be empty")
    if "\x00" in keyword:
        raise ValueError("PNG tEXt keyword must not contain null bytes")
    key_bytes = keyword.encode("latin-1", errors="replace")[:79]
    val_bytes = text.encode("latin-1", errors="replace")
    return PNGChunk(chunk_type=b"tEXt", data=key_bytes + b"\x00" + val_bytes)


def create_itxt_chunk(keyword: str, text: str, compressed: bool = False) -> PNGChunk:
    """Create an RFC-2083 iTXt (International Textual Data) chunk.

    Args:
        keyword: String keyword (1-79 chars).
        text: Text value string.
        compressed: Whether to compress the text using zlib deflate.

    Returns:
        PNGChunk with type b'iTXt'.
    """
    key_bytes = keyword.encode("utf-8")[:79]
    comp_flag = b"\x01" if compressed else b"\x00"
    comp_method = b"\x00"
    lang_tag = b""
    trans_key = b""
    text_bytes = zlib.compress(text.encode("utf-8")) if compressed else text.encode("utf-8")
    data = (
        key_bytes
        + b"\x00"
        + comp_flag
        + comp_method
        + lang_tag
        + b"\x00"
        + trans_key
        + b"\x00"
        + text_bytes
    )
    return PNGChunk(chunk_type=b"iTXt", data=data)


def inject_png_metadata(
    png_bytes: bytes,
    metadata: dict[str, str],
) -> bytes:
    """Inject tEXt metadata chunks into existing PNG bytes prior to IEND.

    Args:
        png_bytes: Original PNG bytes.
        metadata: Key-value dictionary of metadata to embed.

    Returns:
        New PNG bytes with embedded metadata chunks.
    """
    chunks = read_png_chunks(png_bytes)
    output_parts = [PNG_SIGNATURE]

    # Collect existing chunks up to IEND, dropping text chunks whose key is replaced
    keys_to_replace = {str(k) for k in metadata}
    iend_chunk: PNGChunk | None = None
    for chunk in chunks:
        if chunk.chunk_type == b"IEND":
            iend_chunk = chunk
        elif chunk.chunk_type in (b"tEXt", b"iTXt"):
            parts = chunk.data.split(b"\x00", 1)
            encoding = "latin-1" if chunk.chunk_type == b"tEXt" else "utf-8"
            existing_key = parts[0].decode(encoding, errors="replace") if parts else ""
            if existing_key in keys_to_replace:
                continue
            output_parts.append(chunk.to_bytes())
        else:
            output_parts.append(chunk.to_bytes())

    # Insert new tEXt chunks
    for key, val in sorted(metadata.items()):
        chunk = create_text_chunk(str(key), str(val))
        output_parts.append(chunk.to_bytes())

    # Append IEND chunk
    if iend_chunk is None:
        iend_chunk = PNGChunk(chunk_type=b"IEND", data=b"")
    output_parts.append(iend_chunk.to_bytes())

    return b"".join(output_parts)
