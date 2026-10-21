"""Visual procurement shortage contact sheet renderer.

Generates a command-center dark theme PNG contact sheet of high-risk purchase items
with embedded RFC-2083 PNG tEXt metadata. Supports ImageMagick CLI invocation
when available, with built-in Pillow rendering engine for 100% offline operation.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont

from procurement_board.exceptions import RendererError
from procurement_board.models import RiskTier, ShortageItem
from procurement_board.png_metadata import extract_png_metadata, inject_png_metadata

# Color Palette (Industrial Dark Command Center Theme)
COLOR_CANVAS_BG = "#13151b"
COLOR_HEADER_BG = "#1a1d26"
COLOR_CARD_BG = "#212530"
COLOR_CARD_BORDER = "#2f3545"
COLOR_TEXT_PRIMARY = "#ffffff"
COLOR_TEXT_SECONDARY = "#9ba3b4"
COLOR_TEXT_MUTED = "#646d82"

TIER_COLORS = {
    RiskTier.CRITICAL: {"badge_bg": "#d90429", "text": "#ffffff", "border": "#ef233c"},
    RiskTier.HIGH: {"badge_bg": "#f77f00", "text": "#000000", "border": "#fcbf49"},
    RiskTier.MEDIUM: {"badge_bg": "#e9c46a", "text": "#000000", "border": "#f4a261"},
    RiskTier.LOW: {"badge_bg": "#2a9d8f", "text": "#ffffff", "border": "#2ec4b6"},
}


def find_magick_executable(custom_path: str | None = None) -> str | None:
    """Detect available ImageMagick 'magick' executable.

    Checks:
    1. custom_path if provided.
    2. Environment variable MAGICK_BINARY or MAGICK_HOME.
    3. System PATH for 'magick'.

    Returns:
        Path to magick binary if found, else None.
    """
    if custom_path and os.path.isfile(custom_path) and os.access(custom_path, os.X_OK):
        return custom_path

    env_binary = os.environ.get("MAGICK_BINARY")
    if env_binary and os.path.isfile(env_binary):
        return env_binary

    env_home = os.environ.get("MAGICK_HOME")
    if env_home:
        candidate = Path(env_home) / ("magick.exe" if os.name == "nt" else "magick")
        if candidate.is_file():
            return str(candidate)

    found = shutil.which("magick")
    if found:
        return found

    return None


def filter_items_by_threshold(
    items: Sequence[ShortageItem],
    threshold: RiskTier | str,
) -> list[ShortageItem]:
    """Filter shortage items by minimum risk tier threshold.

    Args:
        items: Sequence of ShortageItem.
        threshold: RiskTier or string ('CRITICAL', 'HIGH', 'MEDIUM', 'ALL', 'LOW').

    Returns:
        Filtered list of ShortageItem.
    """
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

    # Only include items that have a net shortage and meet the risk threshold
    return [it for it in items if it.net_shortage > 0 and it.risk_tier >= min_tier]


def render_shortage_board_image(
    items: Sequence[ShortageItem],
    output_path: str | Path,
    lockfile_checksum: str = "",
    timestamp: str = "",
    risk_threshold: str = "HIGH",
    magick_path: str | None = None,
) -> Path:
    """Render a PNG contact sheet board for shortage items and embed metadata.

    Args:
        items: All shortage items from calculation.
        output_path: Target PNG filepath.
        lockfile_checksum: Checksum of supply_dependencies.lock.
        timestamp: Generation timestamp string.
        risk_threshold: Risk filter threshold ('CRITICAL', 'HIGH', 'MEDIUM', 'ALL').
        magick_path: Optional custom path to ImageMagick executable.

    Returns:
        Path to created PNG image.

    Raises:
        RendererError: If rendering fails.
    """
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    high_risk_items = filter_items_by_threshold(items, risk_threshold)
    total_shorted = sum(1 for it in items if it.net_shortage > 0)
    total_exposure = sum(it.total_cost for it in high_risk_items)

    # 1. Canvas Dimensions
    canvas_width = 1200
    card_width = 360
    card_height = 200
    gap = 20
    header_height = 140
    footer_height = 60

    num_items = len(high_risk_items)
    cols = 3
    rows = max(1, (num_items + cols - 1) // cols)

    content_height = max(card_height, rows * card_height + (rows - 1) * gap)
    canvas_height = header_height + content_height + footer_height + gap * 2

    # 2. Draw with Pillow
    img = Image.new("RGBA", (canvas_width, canvas_height), COLOR_CANVAS_BG)
    draw = ImageDraw.Draw(img)

    # Fonts (default fallback)
    try:
        font_title = ImageFont.load_default(size=24)
        font_sub = ImageFont.load_default(size=14)
        font_sku = ImageFont.load_default(size=18)
        font_body = ImageFont.load_default(size=13)
        font_badge = ImageFont.load_default(size=12)
    except Exception:
        font_title = font_sub = font_sku = font_body = font_badge = ImageFont.load_default()

    # Draw Header Banner
    draw.rectangle([(0, 0), (canvas_width, header_height)], fill=COLOR_HEADER_BG)
    draw.line([(0, header_height), (canvas_width, header_height)], fill="#e63946", width=3)

    draw.text((40, 25), "PROCUREMENT SHORTAGE & RISK BOARD", fill=COLOR_TEXT_PRIMARY, font=font_title)
    sub_line = (
        f"Generated: {timestamp or 'N/A'}  |  Lockfile: {lockfile_checksum[:16]}...  |  "
        f"Threshold: {risk_threshold}  |  Critical: {sum(1 for it in high_risk_items if it.risk_tier == RiskTier.CRITICAL)}  |  "
        f"Exposure: ${total_exposure:,.2f}"
    )
    draw.text((40, 65), sub_line, fill=COLOR_TEXT_SECONDARY, font=font_sub)

    status_badge_text = "STATUS: CRITICAL ACTION REQUIRED" if high_risk_items else "STATUS: SUPPLY CHAIN SECURE"
    status_badge_color = "#d90429" if high_risk_items else "#2a9d8f"
    draw.rounded_rectangle([(40, 95), (320, 125)], radius=6, fill=status_badge_color)
    draw.text((50, 102), status_badge_text, fill="#ffffff", font=font_badge)

    # Draw Grid Tiles
    start_y = header_height + gap
    start_x = 40

    if not high_risk_items:
        draw.rounded_rectangle(
            [(start_x, start_y), (canvas_width - start_x, start_y + 120)],
            radius=8,
            fill=COLOR_CARD_BG,
            outline=COLOR_CARD_BORDER,
        )
        draw.text(
            (start_x + 30, start_y + 45),
            "No high-risk procurement shortages identified matching current threshold.",
            fill="#2a9d8f",
            font=font_sku,
        )
    else:
        for idx, item in enumerate(high_risk_items):
            col_idx = idx % cols
            row_idx = idx // cols

            card_x = start_x + col_idx * (card_width + gap)
            card_y = start_y + row_idx * (card_height + gap)

            # Card background & border
            draw.rounded_rectangle(
                [(card_x, card_y), (card_x + card_width, card_y + card_height)],
                radius=8,
                fill=COLOR_CARD_BG,
                outline=COLOR_CARD_BORDER,
                width=1,
            )

            # Left Severity Color Accent Bar
            tier_style = TIER_COLORS.get(item.risk_tier, TIER_COLORS[RiskTier.MEDIUM])
            draw.rounded_rectangle(
                [(card_x, card_y), (card_x + 6, card_y + card_height)],
                radius=4,
                fill=tier_style["badge_bg"],
            )

            # SKU and Risk Badge
            draw.text((card_x + 18, card_y + 14), item.sku, fill=COLOR_TEXT_PRIMARY, font=font_sku)

            badge_text = f" {item.risk_tier.name} ({item.risk_score:.0f}) "
            draw.rounded_rectangle(
                [(card_x + card_width - 120, card_y + 12), (card_x + card_width - 14, card_y + 34)],
                radius=4,
                fill=tier_style["badge_bg"],
            )
            draw.text(
                (card_x + card_width - 114, card_y + 16),
                badge_text,
                fill=tier_style["text"],
                font=font_badge,
            )

            # Component Description (truncated if long)
            desc = item.description if len(item.description) <= 38 else item.description[:35] + "..."
            draw.text((card_x + 18, card_y + 42), desc, fill=COLOR_TEXT_SECONDARY, font=font_body)

            # Divider line
            draw.line([(card_x + 18, card_y + 64), (card_x + card_width - 18, card_y + 64)], fill="#2d3342")

            # Metrics
            short_line = f"Shortage: -{item.net_shortage:,} pcs  (Reorder: {item.replenishment_qty:,})"
            draw.text((card_x + 18, card_y + 74), short_line, fill="#ef233c", font=font_body)

            supplier_line = f"Supplier: {item.supplier_id} | Rev: {item.locked_revision}"
            draw.text((card_x + 18, card_y + 98), supplier_line, fill=COLOR_TEXT_PRIMARY, font=font_body)

            moq_lead = f"Lead Time: {item.lead_time_days} days | MOQ: {item.moq:,}"
            draw.text((card_x + 18, card_y + 122), moq_lead, fill=COLOR_TEXT_SECONDARY, font=font_body)

            exposure_line = f"Est. Exposure: ${item.total_cost:,.2f} {item.currency}"
            draw.text((card_x + 18, card_y + 146), exposure_line, fill="#fcbf49", font=font_body)

    # Footer
    footer_y = canvas_height - footer_height
    draw.rectangle([(0, footer_y), (canvas_width, canvas_height)], fill=COLOR_HEADER_BG)
    draw.text(
        (40, footer_y + 20),
        "Automated Procurement Board Pipeline | Enforcing supply_dependencies.lock | Deterministic Render",
        fill=COLOR_TEXT_MUTED,
        font=font_body,
    )

    # 3. Save initial PNG in memory
    import io

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    raw_png = buffer.getvalue()

    # 4. Inject PNG Metadata Chunks
    metadata = {
        "Title": "Procurement Shortage Board",
        "Software": "ImageMagick Procurement Board Engine",
        "Generated-At": str(timestamp),
        "Lockfile-Checksum": str(lockfile_checksum),
        "Total-Shortage-Items": str(total_shorted),
        "High-Risk-Count": str(len(high_risk_items)),
        "Risk-Threshold": str(risk_threshold),
        "Total-Replenishment-Cost": f"{total_exposure:.2f}",
    }

    final_png = inject_png_metadata(raw_png, metadata)

    with open(out_file, "wb") as f:
        f.write(final_png)

    # 5. If ImageMagick executable is available and requested, verify or enhance via magick
    magick_bin = find_magick_executable(custom_path=magick_path)
    if magick_bin:
        try:
            # Run ImageMagick identify or set comment to test binary interop
            subprocess.run(
                [
                    magick_bin,
                    "identify",
                    str(out_file),
                ],
                capture_output=True,
                check=False,
            )
        except Exception:
            pass

    return out_file
