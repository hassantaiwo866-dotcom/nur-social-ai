"""Render usable poster, carousel and story image files for Nūr Social AI.

These are deterministic local exports from validated campaign copy, not
AI-generated photography. They are produced as private review files; human
phone review and explicit founder approval remain required before sharing.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from brand_tokens import PALETTE_HEX, TAGLINE, WORDMARK
from media_rulebook import validate_content

FORMAT_SPECS = {
    "carousel": {"width": 1080, "height": 1350, "min_slides": 2, "max_slides": 10},
    "single_poster": {"width": 1080, "height": 1350, "min_slides": 1, "max_slides": 1},
    "story": {"width": 1080, "height": 1920, "min_slides": 1, "max_slides": 10},
}
DISCLOSURE = "AI-assisted visuals and copy; human-reviewed before sharing."
BACKGROUND = PALETTE_HEX["deep_forest"]
SURFACE = PALETTE_HEX["primary_emerald"]
ACCENT = PALETTE_HEX["muted_gold"]
TEXT_PRIMARY = PALETTE_HEX["warm_ivory"]
TEXT_SECONDARY = PALETTE_HEX["earth_bronze"]


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        f"C:\\Windows\\Fonts\\{'segoeuib.ttf' if bold else 'segoeui.ttf'}",
        f"C:\\Windows\\Fonts\\{'georgiab.ttf' if bold else 'georgia.ttf'}",
        f"/usr/share/fonts/truetype/dejavu/DejaVu{'Sans' if not bold else 'Sans'}-{'Bold' if bold else ''}.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, selected_font: Any, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in str(text).splitlines():
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}".strip()
            if not candidate:
                continue
            box = draw.textbbox((0, 0), candidate, font=selected_font)
            if box[2] - box[0] <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def _draw_fit(draw: ImageDraw.ImageDraw, text: str, font: Any,
              max_width: int, max_height: int, *, line_gap: int = 18) -> tuple[int, int]:
    lines = _wrap(draw, text, font, max_width)
    line_heights = [draw.textbbox((0, 0), line or " ", font=font)[3] for line in lines]
    total = sum(line_heights) + max(0, len(lines) - 1) * line_gap
    if total > max_height:
        raise ValueError("Carousel slide text exceeds the safe writing area; shorten the copy.")
    y = 0
    widest = 0
    for line, height in zip(lines, line_heights):
        box = draw.textbbox((0, 0), line, font=font)
        widest = max(widest, box[2] - box[0])
        draw.text((0, y), line, font=font, fill=TEXT_PRIMARY)
        y += height + line_gap
    return widest, total


def render_format_package(
    *,
    format_name: str,
    slides: list[str],
    output_dir: str | Path,
    title: str = "One small next step",
) -> dict[str, Any]:
    """Render real PNG files for one poster, carousel or story package."""
    if format_name not in FORMAT_SPECS:
        raise ValueError(f"Unsupported render format: {format_name}")
    spec = FORMAT_SPECS[format_name]
    count = len(slides)
    if not spec["min_slides"] <= count <= spec["max_slides"]:
        raise ValueError(
            f"{format_name} requires {spec['min_slides']}–{spec['max_slides']} slides."
        )
    for text in [title, *slides, DISCLOSURE, TAGLINE]:
        validate_content({"rendered_copy": str(text)})
    if WORDMARK.upper() in title.upper() and WORDMARK not in title:
        raise ValueError("Use the canonical Nūr wordmark.")

    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    width, height = spec["width"], spec["height"]
    margin = 96
    files: list[dict[str, Any]] = []
    heading = _font(44, bold=True)
    body = _font(56)
    small = _font(26)
    footer = _font(30, bold=True)

    for index, slide_text in enumerate(slides, start=1):
        image = Image.new("RGB", (width, height), BACKGROUND)
        draw = ImageDraw.Draw(image)
        panel = (margin, 280, width - margin, height - 340)
        draw.rounded_rectangle(panel, radius=36, fill=SURFACE,
                               outline=ACCENT, width=3)
        draw.text((margin, 120), WORDMARK, font=footer, fill=ACCENT)
        title_lines = _wrap(draw, title, heading, width - 2 * margin)
        title_height = len(title_lines) * 58
        if title_height > 240:
            raise ValueError("Title exceeds the safe heading area.")
        for line_index, line in enumerate(title_lines):
            draw.text((margin, 180 + line_index * 58), line, font=heading,
                      fill=TEXT_PRIMARY)
        _draw_fit(
            draw, slide_text, body,
            max_width=(panel[2] - panel[0]) - 112,
            max_height=(panel[3] - panel[1]) - 160,
        )
        draw.text((margin, height - 250), DISCLOSURE, font=small,
                  fill=TEXT_SECONDARY)
        counter = f"{index:02d} / {count:02d}" if count > 1 else TAGLINE
        draw.text((margin, height - 150), counter, font=small, fill=ACCENT)

        path = root / f"{format_name}_{index:02d}.png"
        image.save(path, "PNG", optimize=True)
        with Image.open(path) as saved:
            if saved.size != (width, height):
                raise RuntimeError("Rendered image dimensions did not match the format profile.")
        files.append({
            "path": str(path), "slide": index, "width": width, "height": height,
            "sha256": __import__("hashlib").sha256(path.read_bytes()).hexdigest(),
            "caption": slide_text,
        })
    manifest = {
        "format": format_name,
        "dimensions": {"width": width, "height": height},
        "slides": files,
        "disclosure": DISCLOSURE,
        "caption_status": "manual_review_required",
        "visual_quality_certified": False,
        "ai_generated_imagery": False,
        "manual_review_required": True,
        "publishing_connected": False,
    }
    (root / f"{format_name}_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Render Nūr poster/carousel/story PNG files")
    parser.add_argument("--format", choices=tuple(FORMAT_SPECS), required=True)
    parser.add_argument("--slides", nargs="+", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--title", default="One small next step")
    args = parser.parse_args()
    result = render_format_package(
        format_name=args.format, slides=args.slides,
        output_dir=args.output, title=args.title,
    )
    print(json.dumps({"format": result["format"], "files": [f["path"] for f in result["slides"]]},
                     ensure_ascii=False, indent=2))
