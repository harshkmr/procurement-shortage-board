"""Visual procurement shortage contact sheet renderer.

Generates an industrial dark-theme PNG contact sheet of high-risk purchase items
with embedded RFC-2083 PNG tEXt metadata. Uses ImageMagick CLI (magick) when
available, with a built-in Pillow rendering engine for 100% offline operation.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont

from procurement_board.exceptions import RendererError
from procurement_board.models import RiskTier, ShortageItem
from procurement_board.png_metadata import extract_png_metadata, inject_png_metadata

# Typed Color Palette Constants (Industrial Dark Command Center Theme)
COLOR_CANVAS_BG: str = "#13151b"
COLOR_HEADER_BG: str = "#1a1d26"
COLOR_CARD_BG: str = "#212530"
COLOR_CARD_BORDER: str = "#2f3545"
COLOR_TEXT_PRIMARY: str = "#ffffff"
COLOR_TEXT_SECONDARY: str = "#9ba3b4"
COLOR_TEXT_MUTED: str = "#646d82"

TIER_COLORS: dict[RiskTier, dict[str, str]] = {
    RiskTier.CRITICAL: {"badge_bg": "#d90429", "text": "#ffffff", "border": "#ef233c"},
    RiskTier.HIGH: {"badge_bg": "#f77f00", "text": "#000000", "border": "#fcbf49"},
    RiskTier.MEDIUM: {"badge_bg": "#e9c46a", "text": "#000000", "border": "#f4a261"},
    RiskTier.LOW: {"badge_bg": "#2a9d8f", "text": "#ffffff", "border": "#2ec4b6"},
}


def _is_executable_file(path: str | Path) -> bool:
    """Return True if path points to an existing executable file."""
    return os.path.isfile(path) and os.access(path, os.X_OK)


def find_magick_executable(custom_path: str | None = None) -> str | None:
    """Detect available ImageMagick 'magick' executable."""
    if custom_path and _is_executable_file(custom_path):
        return custom_path

    env_binary = os.environ.get("MAGICK_BINARY")
    if env_binary and _is_executable_file(env_binary):
        return env_binary

    env_home = os.environ.get("MAGICK_HOME")
    if env_home:
        candidate = Path(env_home) / ("magick.exe" if os.name == "nt" else "magick")
        if _is_executable_file(candidate):
            return str(candidate)

    found = shutil.which("magick")
    if found:
        return found

    return None


def filter_items_by_threshold(
    items: Sequence[ShortageItem],
    threshold: RiskTier | str,
) -> list[ShortageItem]:
    """Filter shortage items by minimum risk tier threshold."""
    if isinstance(threshold, str):
        t_str = threshold.upper()
        if t_str == "ALL":
            min_tier = RiskTier.LOW
        else:
            try:
                min_tier = RiskTier[t_str]
            except KeyError:
                min_tier = RiskTier.HIGH
    else:
        min_tier = threshold

    return [it for it in items if it.net_shortage > 0 and it.risk_tier >= min_tier]


def _compute_canvas_dimensions(item_count: int) -> dict[str, int]:
    """Compute grid and canvas pixel dimensions based on item count."""
    canvas_width = 1200
    card_width = 360
    card_height = 200
    gap = 20
    header_height = 140
    footer_height = 60
    cols = 3
    rows = max(1, (item_count + cols - 1) // cols)
    content_height = max(card_height, rows * card_height + (rows - 1) * gap)
    canvas_height = header_height + content_height + footer_height + gap * 2
    return {
        "width": canvas_width,
        "height": canvas_height,
        "card_w": card_width,
        "card_h": card_height,
        "gap": gap,
        "header_h": header_height,
        "footer_h": footer_height,
        "cols": cols,
        "rows": rows,
    }


def _draw_header(
    draw: ImageDraw.ImageDraw,
    dims: dict[str, int],
    timestamp: str,
    checksum: str,
    threshold: str,
    high_risk_items: list[ShortageItem],
    exposure: float,
) -> None:
    """Draw top header banner with summary metrics."""
    w, h_h = dims["width"], dims["header_h"]
    draw.rectangle([(0, 0), (w, h_h)], fill=COLOR_HEADER_BG)
    draw.line([(0, h_h), (w, h_h)], fill="#e63946", width=3)

    font = ImageFont.load_default()
    draw.text((40, 25), "PROCUREMENT SHORTAGE & RISK BOARD", fill=COLOR_TEXT_PRIMARY, font=font)

    crit_count = sum(1 for it in high_risk_items if it.risk_tier == RiskTier.CRITICAL)
    sub = (
        f"Generated: {timestamp or 'N/A'}  |  Lockfile: {checksum[:16]}...  |  "
        f"Threshold: {threshold}  |  Critical: {crit_count}  |  Exposure: ${exposure:,.2f}"
    )
    draw.text((40, 65), sub, fill=COLOR_TEXT_SECONDARY, font=font)

    status_text = "STATUS: CRITICAL ACTION REQUIRED" if high_risk_items else "STATUS: SUPPLY CHAIN SECURE"
    status_color = "#d90429" if high_risk_items else "#2a9d8f"
    draw.rounded_rectangle([(40, 95), (320, 125)], radius=6, fill=status_color)
    draw.text((50, 102), status_text, fill="#ffffff", font=font)


def _draw_card(
    draw: ImageDraw.ImageDraw,
    item: ShortageItem,
    card_x: int,
    card_y: int,
    dims: dict[str, int],
) -> None:
    """Draw a single component shortage card on the canvas."""
    cw, ch = dims["card_w"], dims["card_h"]
    draw.rounded_rectangle([(card_x, card_y), (card_x + cw, card_y + ch)], radius=8, fill=COLOR_CARD_BG, outline=COLOR_CARD_BORDER)

    tier_style = TIER_COLORS.get(item.risk_tier, TIER_COLORS[RiskTier.MEDIUM])
    draw.rounded_rectangle([(card_x, card_y), (card_x + 6, card_y + ch)], radius=4, fill=tier_style["badge_bg"])

    font = ImageFont.load_default()
    draw.text((card_x + 18, card_y + 14), item.sku, fill=COLOR_TEXT_PRIMARY, font=font)

    badge = f" {item.risk_tier.name} ({item.risk_score:.0f}) "
    draw.rounded_rectangle([(card_x + cw - 120, card_y + 12), (card_x + cw - 14, card_y + 34)], radius=4, fill=tier_style["badge_bg"])
    draw.text((card_x + cw - 114, card_y + 16), badge, fill=tier_style["text"], font=font)

    desc = item.description if len(item.description) <= 38 else item.description[:35] + "..."
    draw.text((card_x + 18, card_y + 42), desc, fill=COLOR_TEXT_SECONDARY, font=font)
    draw.line([(card_x + 18, card_y + 64), (card_x + cw - 18, card_y + 64)], fill="#2d3342")

    draw.text((card_x + 18, card_y + 74), f"Shortage: -{item.net_shortage:,} pcs (Reorder: {item.replenishment_qty:,})", fill="#ef233c", font=font)
    draw.text((card_x + 18, card_y + 98), f"Supplier: {item.supplier_id} | Rev: {item.locked_revision}", fill=COLOR_TEXT_PRIMARY, font=font)
    draw.text((card_x + 18, card_y + 122), f"Lead Time: {item.lead_time_days} days | MOQ: {item.moq:,}", fill=COLOR_TEXT_SECONDARY, font=font)
    draw.text((card_x + 18, card_y + 146), f"Est. Exposure: ${item.total_cost:,.2f} {item.currency}", fill="#fcbf49", font=font)


def _draw_empty_state(draw: ImageDraw.ImageDraw, dims: dict[str, int]) -> None:
    """Draw empty state card when no shortages meet threshold."""
    start_x, start_y = 40, dims["header_h"] + dims["gap"]
    draw.rounded_rectangle([(start_x, start_y), (dims["width"] - start_x, start_y + 120)], radius=8, fill=COLOR_CARD_BG, outline=COLOR_CARD_BORDER)
    font = ImageFont.load_default()
    draw.text((start_x + 30, start_y + 45), "No high-risk procurement shortages identified matching current threshold.", fill="#2a9d8f", font=font)


def _draw_footer(draw: ImageDraw.ImageDraw, dims: dict[str, int]) -> None:
    """Draw footer bar with pipeline notes."""
    w, h, f_h = dims["width"], dims["height"], dims["footer_h"]
    footer_y = h - f_h
    draw.rectangle([(0, footer_y), (w, h)], fill=COLOR_HEADER_BG)
    font = ImageFont.load_default()
    draw.text((40, footer_y + 20), "Automated Procurement Board Pipeline | Enforcing supply_dependencies.lock | Deterministic Render", fill=COLOR_TEXT_MUTED, font=font)


def _render_pillow_canvas(
    high_risk_items: list[ShortageItem],
    total_exposure: float,
    checksum: str,
    timestamp: str,
    threshold: str,
) -> bytes:
    """Render board using pure Python Pillow engine."""
    dims = _compute_canvas_dimensions(len(high_risk_items))
    img = Image.new("RGBA", (dims["width"], dims["height"]), COLOR_CANVAS_BG)
    draw = ImageDraw.Draw(img)

    _draw_header(draw, dims, timestamp, checksum, threshold, high_risk_items, total_exposure)

    if not high_risk_items:
        _draw_empty_state(draw, dims)
    else:
        start_x, start_y = 40, dims["header_h"] + dims["gap"]
        for idx, item in enumerate(high_risk_items):
            col_idx = idx % dims["cols"]
            row_idx = idx // dims["cols"]
            card_x = start_x + col_idx * (dims["card_w"] + dims["gap"])
            card_y = start_y + row_idx * (dims["card_h"] + dims["gap"])
            _draw_card(draw, item, card_x, card_y, dims)

    _draw_footer(draw, dims)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _escape_magick_text(text: str) -> str:
    """Escape special characters interpreted by ImageMagick -annotate."""
    escaped = text.replace("\\", "\\\\").replace("%", "%%")
    if escaped.startswith("@"):
        escaped = "\\" + escaped
    return escaped


def _build_imagemagick_commands(
    high_risk_items: list[ShortageItem],
    dims: dict[str, int],
    out_file: Path,
    magick_bin: str,
    timestamp: str,
    checksum: str,
    threshold: str,
    exposure: float,
) -> list[str]:
    """Construct ImageMagick CLI command list for compositing the board."""
    w, h = dims["width"], dims["height"]
    h_h = dims["header_h"]
    crit_count = sum(1 for it in high_risk_items if it.risk_tier == RiskTier.CRITICAL)

    status_text = (
        "STATUS: CRITICAL ACTION REQUIRED" if high_risk_items else "STATUS: SUPPLY CHAIN SECURE"
    )
    status_color = "#d90429" if high_risk_items else "#2a9d8f"

    cmd = [
        magick_bin,
        "-size", f"{w}x{h}", f"xc:{COLOR_CANVAS_BG}",
        "-fill", COLOR_HEADER_BG, "-draw", f"rectangle 0,0 {w},{h_h}",
        "-stroke", "#e63946", "-strokewidth", "3", "-draw", f"line 0,{h_h} {w},{h_h}",
        "-stroke", "none",
        "-fill", COLOR_TEXT_PRIMARY, "-pointsize", "22",
        "-annotate", "+40+45", "PROCUREMENT SHORTAGE & RISK BOARD",
        "-fill", COLOR_TEXT_SECONDARY, "-pointsize", "13",
        "-annotate", "+40+75", _escape_magick_text(
            f"Generated: {timestamp or 'N/A'} | Lockfile: {checksum[:16]}... | "
            f"Threshold: {threshold} | Critical: {crit_count} | Exposure: ${exposure:,.2f}"
        ),
        "-fill", status_color, "-draw", "roundrectangle 40,95 320,125 6,6",
        "-fill", "#ffffff", "-pointsize", "12", "-annotate", "+50+114", status_text,
    ]

    start_x, start_y = 40, h_h + dims["gap"]
    if not high_risk_items:
        cmd.extend([
            "-fill", COLOR_CARD_BG, "-stroke", COLOR_CARD_BORDER, "-strokewidth", "1",
            "-draw", f"roundrectangle {start_x},{start_y} {w - start_x},{start_y + 120} 8,8",
            "-stroke", "none",
            "-fill", "#2a9d8f", "-pointsize", "14",
            "-annotate", f"+{start_x + 30}+{start_y + 62}",
            "No high-risk procurement shortages identified matching current threshold.",
        ])
    else:
        for idx, item in enumerate(high_risk_items):
            col = idx % dims["cols"]
            row = idx // dims["cols"]
            cx = start_x + col * (dims["card_w"] + dims["gap"])
            cy = start_y + row * (dims["card_h"] + dims["gap"])
            cw, ch = dims["card_w"], dims["card_h"]
            tier_style = TIER_COLORS.get(item.risk_tier, TIER_COLORS[RiskTier.MEDIUM])
            badge = _escape_magick_text(f" {item.risk_tier.name} ({item.risk_score:.0f}) ")

            cmd.extend([
                "-fill", COLOR_CARD_BG, "-stroke", COLOR_CARD_BORDER, "-strokewidth", "1",
                "-draw", f"roundrectangle {cx},{cy} {cx + cw},{cy + ch} 8,8",
                "-stroke", "none",
                "-fill", tier_style["badge_bg"],
                "-draw", f"roundrectangle {cx},{cy} {cx + 6},{cy + ch} 4,4",
                "-fill", COLOR_TEXT_PRIMARY, "-pointsize", "16",
                "-annotate", f"+{cx + 18}+{cy + 30}", _escape_magick_text(item.sku),
                "-fill", tier_style["badge_bg"],
                "-draw", f"roundrectangle {cx + cw - 120},{cy + 12} {cx + cw - 14},{cy + 34} 4,4",
                "-fill", tier_style["text"], "-pointsize", "11",
                "-annotate", f"+{cx + cw - 114}+{cy + 27}", badge,
                "-fill", COLOR_TEXT_SECONDARY, "-pointsize", "12",
                "-annotate", f"+{cx + 18}+{cy + 50}", _escape_magick_text(item.description[:35]),
                "-fill", "#ef233c", "-pointsize", "12",
                "-annotate", f"+{cx + 18}+{cy + 85}",
                _escape_magick_text(
                    f"Shortage: -{item.net_shortage:,} pcs (Reorder: {item.replenishment_qty:,})"
                ),
                "-fill", COLOR_TEXT_PRIMARY, "-pointsize", "12",
                "-annotate", f"+{cx + 18}+{cy + 110}",
                _escape_magick_text(f"Supplier: {item.supplier_id} | Rev: {item.locked_revision}"),
                "-fill", COLOR_TEXT_SECONDARY, "-pointsize", "12",
                "-annotate", f"+{cx + 18}+{cy + 135}",
                _escape_magick_text(f"Lead Time: {item.lead_time_days} days | MOQ: {item.moq:,}"),
                "-fill", "#fcbf49", "-pointsize", "12",
                "-annotate", f"+{cx + 18}+{cy + 160}",
                _escape_magick_text(f"Est. Exposure: ${item.total_cost:,.2f} {item.currency}"),
            ])

    footer_y = h - dims["footer_h"]
    cmd.extend([
        "-fill", COLOR_HEADER_BG, "-draw", f"rectangle 0,{footer_y} {w},{h}",
        "-fill", COLOR_TEXT_MUTED, "-pointsize", "11",
        "-annotate", f"+40+{footer_y + 34}",
        "Automated Procurement Board Pipeline | Enforcing supply_dependencies.lock | "
        "Deterministic Render",
    ])

    cmd.append(str(out_file))
    return cmd


def _render_imagemagick_canvas(
    high_risk_items: list[ShortageItem],
    total_exposure: float,
    checksum: str,
    timestamp: str,
    threshold: str,
    magick_bin: str,
) -> bytes:
    """Render board using ImageMagick CLI."""
    dims = _compute_canvas_dimensions(len(high_risk_items))
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        cmd = _build_imagemagick_commands(
            high_risk_items=high_risk_items,
            dims=dims,
            out_file=tmp_path,
            magick_bin=magick_bin,
            timestamp=timestamp,
            checksum=checksum,
            threshold=threshold,
            exposure=total_exposure,
        )
        result = subprocess.run(cmd, capture_output=True, check=False)
        if result.returncode != 0:
            err_text = result.stderr.decode("utf-8", errors="replace")
            raise RendererError(
                f"ImageMagick command failed with exit code {result.returncode}: {err_text}"
            )
        return tmp_path.read_bytes()
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def _build_metadata_dict(
    items: Sequence[ShortageItem],
    high_risk_items: list[ShortageItem],
    total_exposure: float,
    checksum: str,
    timestamp: str,
    threshold: str,
    engine_used: str = "pillow",
) -> dict[str, str]:
    """Create metadata dictionary for PNG chunk injection."""
    total_shorted = sum(1 for it in items if it.net_shortage > 0)
    software = (
        "ImageMagick Procurement Board Engine"
        if engine_used == "imagemagick"
        else "Pillow Procurement Board Engine"
    )
    return {
        "Title": "Procurement Shortage Board",
        "Software": software,
        "Generated-At": str(timestamp),
        "Lockfile-Checksum": str(checksum),
        "Total-Shortage-Items": str(total_shorted),
        "High-Risk-Count": str(len(high_risk_items)),
        "Risk-Threshold": str(threshold),
        "Total-Replenishment-Cost": f"{total_exposure:.2f}",
    }


def render_shortage_board_image(
    items: Sequence[ShortageItem],
    output_path: str | Path,
    lockfile_checksum: str = "",
    timestamp: str = "",
    risk_threshold: str = "HIGH",
    magick_path: str | None = None,
    engine: str = "auto",
) -> Path:
    """Render a PNG contact sheet board for shortage items and embed metadata.

    Args:
        items: All shortage items from calculation.
        output_path: Target PNG filepath.
        lockfile_checksum: Checksum of supply_dependencies.lock.
        timestamp: Generation timestamp string.
        risk_threshold: Risk filter threshold ('CRITICAL', 'HIGH', 'MEDIUM', 'ALL').
        magick_path: Optional custom path to ImageMagick executable.
        engine: Rendering engine ('auto', 'imagemagick', 'pillow').

    Returns:
        Path to created PNG image.

    Raises:
        RendererError: If rendering fails.
    """
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    high_risk_items = filter_items_by_threshold(items, risk_threshold)
    total_exposure = sum(it.total_cost for it in high_risk_items)

    magick_bin = find_magick_executable(custom_path=magick_path)
    use_magick = False
    if engine == "imagemagick":
        if not magick_bin:
            raise RendererError("ImageMagick engine requested but 'magick' executable not found")
        use_magick = True
    elif engine == "auto" and magick_bin:
        use_magick = True

    raw_png: bytes | None = None
    engine_used = "pillow"
    if use_magick and magick_bin:
        try:
            raw_png = _render_imagemagick_canvas(
                high_risk_items=high_risk_items,
                total_exposure=total_exposure,
                checksum=lockfile_checksum,
                timestamp=timestamp,
                threshold=risk_threshold,
                magick_bin=magick_bin,
            )
            engine_used = "imagemagick"
        except Exception as err:
            if engine == "imagemagick":
                raise
            print(
                f"[WARN] ImageMagick render failed ({err}); falling back to Pillow engine.",
                file=sys.stderr,
            )
            raw_png = None

    if raw_png is None:
        raw_png = _render_pillow_canvas(
            high_risk_items=high_risk_items,
            total_exposure=total_exposure,
            checksum=lockfile_checksum,
            timestamp=timestamp,
            threshold=risk_threshold,
        )
        engine_used = "pillow"

    metadata = _build_metadata_dict(
        items=items,
        high_risk_items=high_risk_items,
        total_exposure=total_exposure,
        checksum=lockfile_checksum,
        timestamp=timestamp,
        threshold=risk_threshold,
        engine_used=engine_used,
    )

    final_png = inject_png_metadata(raw_png, metadata)
    out_file.write_bytes(final_png)

    return out_file
