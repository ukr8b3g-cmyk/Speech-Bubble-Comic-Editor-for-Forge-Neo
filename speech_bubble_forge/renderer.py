"""Pillow layout compatibility renderer. Browser Canvas is the current export path.

Shared asset discovery lives in asset_catalog.py; keep this module's public
rendering contract for saved legacy layouts and explicit pillow_layout_v1 clients.
"""
import hashlib
import json
import math
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path, PurePosixPath

import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont

from speech_bubble_forge.asset_catalog import (
    _BASIC_SYMBOL_KINDS,
    _FRAME_ASSETS,
    _FRAME_ASSETS_2X,
    _FRAME_DISCOVERY_WARNINGS,
    _FRAME_PRESETS,
    _FRAME_SCALE_WARNED,
    _MASK_SFX_ASSETS,
    _SHAPE_ASSET_ROOT,
    _cached_rgba_image,
    _frame_asset_path,
    _load_cached_rgba,
    _load_frame_presets,
    _sfx_asset_path,
    get_frame_asset_catalog,
    get_sfx_asset_catalog,
    reload_sfx_asset_catalog,
)
from speech_bubble_forge import asset_catalog
from speech_bubble_forge.user_assets import resolve_user_asset_path

DEFAULT_LAYOUT = {
    "version": 1,
    "elements": [
        {
            "id": "bubble-1",
            "type": "bubble",
            "shape": "oval",
            "x": 580,
            "y": 120,
            "w": 330,
            "h": 250,
            "tail": "bottom-left",
            "fill": "#ffffff",
            "stroke": "#111111",
            "stroke_width": 5,
            "visible": True,
        },
        {
            "id": "text-1",
            "type": "text",
            "x": 610,
            "y": 160,
            "w": 270,
            "h": 180,
            "text": "こんにちは",
            "writing": "vertical",
            "font_size": 54,
            "tracking": 0,
            "font_scale_x": 100,
            "font_scale_y": 100,
            "font_path": "C:/Windows/Fonts/meiryo.ttc",
            "color": "#111111",
            "stroke_width": 0,
            "stroke_color": "#ffffff",
            "shadow_x": 0,
            "shadow_y": 0,
            "shadow_blur": 0,
            "shadow_color": "#000000",
            "bold": False,
            "italic": False,
            "underline": False,
            "strikethrough": False,
            "align": "center",
            "opacity": 1,
            "visible": True,
        },
    ],
}


def _parse_layout(raw):
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        data = DEFAULT_LAYOUT
    if isinstance(data, list):
        return {"version": 1, "elements": data}
    if isinstance(data, dict) and isinstance(data.get("elements"), list):
        return data
    return DEFAULT_LAYOUT


def _rgba(value, default="#00000000"):
    text = str(value or default).strip()
    try:
        if text.startswith("#") and len(text) == 9:
            return (
                int(text[1:3], 16),
                int(text[3:5], 16),
                int(text[5:7], 16),
                int(text[7:9], 16),
            )
        return ImageColor.getcolor(text, "RGBA")
    except ValueError:
        return ImageColor.getcolor(default, "RGBA")


def _font(font_path, size):
    candidates = [
        font_path,
        "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/YuGothM.ttc",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansJP-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, max(1, int(size)))
            except OSError:
                continue
    return ImageFont.load_default()


@lru_cache(maxsize=512)
def _font_path_from_id(font_id):
    if not font_id:
        return None
    roots = []
    if os.name == "nt":
        roots = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts"]
    elif os.sys.platform == "darwin":
        roots = [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library/Fonts"]
    else:
        roots = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".fonts", Path.home() / ".local/share/fonts"]
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.suffix.lower() not in {".ttf", ".otf", ".ttc", ".otc"}:
                continue
            normalized = str(path.resolve())
            if hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:20] == font_id:
                return normalized
    return None


def _text_size(draw, text, font):
    box = draw.textbbox((0, 0), text or " ", font=font)
    return box[2] - box[0], box[3] - box[1]


def _wrap_lines(draw, text, font, max_width, letter_spacing=0):
    lines = []
    for raw_line in str(text or "").split("\n"):
        current = ""
        for char in raw_line:
            candidate = current + char
            if current and _spaced_text_width(draw, candidate, font, letter_spacing) > max_width:
                lines.append(current)
                current = char
            else:
                current = candidate
        lines.append(current)
    return lines or [""]


def _draw_spaced_text(draw, x, y, text, font, fill, stroke_width, stroke_fill, letter_spacing=0, bold=False):
    text = str(text or "")
    if not text:
        return 0.0
    if bold:
        strength = max(1, int(round(getattr(font, "size", 16) * 0.035)))
        offsets = tuple(
            (ox, oy)
            for oy in range(max(1, strength // 2) + 1)
            for ox in range(strength + 1)
        )
    else:
        offsets = ((0, 0),)
    if abs(letter_spacing) < 0.001:
        for ox, oy in offsets:
            draw.text(
                (x + ox, y + oy),
                text,
                font=font,
                fill=fill,
                stroke_width=stroke_width,
                stroke_fill=stroke_fill,
            )
        return float(draw.textlength(text, font=font))
    cursor = x
    for index, char in enumerate(text):
        if index:
            cursor += letter_spacing
        for ox, oy in offsets:
            draw.text(
                (cursor + ox, y + oy),
                char,
                font=font,
                fill=fill,
                stroke_width=stroke_width,
                stroke_fill=stroke_fill,
            )
        cursor += draw.textlength(char, font=font)
    return cursor - x


def _spaced_text_width(draw, text, font, letter_spacing=0):
    chars = list(str(text or ""))
    if not chars:
        return 0.0
    if abs(letter_spacing) < 0.001:
        return float(draw.textlength("".join(chars), font=font))
    return sum(float(draw.textlength(char, font=font)) for char in chars) + letter_spacing * max(0, len(chars) - 1)


_VERTICAL_ROTATE_CLOCKWISE = frozenset(
    "ーｰ―—–‐‑−〜～…‥⋯（）［］｛｝〈〉《》「」『』【】〔〕〖〗〘〙〚〛：；"
)
_VERTICAL_TOP_RIGHT = frozenset(
    "、。，．ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶ"
)
_VERTICAL_GLYPH_SPRITE_CACHE = {}


def _vertical_variation_selector(character):
    codepoint = ord(character)
    return 0xFE00 <= codepoint <= 0xFE0F or 0xE0100 <= codepoint <= 0xE01EF


def _segment_vertical_graphemes(text):
    result = []
    cluster = ""
    join_next = False
    for character in str(text or ""):
        joins = (
            unicodedata.combining(character) != 0
            or unicodedata.category(character).startswith("M")
            or _vertical_variation_selector(character)
            or character == "\u200d"
            or join_next
        )
        if not cluster or joins:
            cluster += character
        else:
            result.append(cluster)
            cluster = character
        join_next = character == "\u200d"
    if cluster:
        result.append(cluster)
    return result


def _vertical_base_character(grapheme):
    for character in str(grapheme or ""):
        if (
            unicodedata.combining(character) == 0
            and not unicodedata.category(character).startswith("M")
            and not _vertical_variation_selector(character)
            and character != "\u200d"
        ):
            return character
    return str(grapheme or "")[:1]


def _vertical_grapheme_policy(grapheme):
    base = _vertical_base_character(grapheme)
    if base in _VERTICAL_ROTATE_CLOCKWISE:
        return "rotate-clockwise", 0.0, 0.0
    if base in _VERTICAL_TOP_RIGHT:
        return "upright-top-right", 0.16, -0.14
    return "upright-center", 0.0, 0.0


def _vertical_text_content_metrics(text, font_size, letter_spacing):
    columns = [
        _segment_vertical_graphemes(line)
        for line in str(text or "").split("\n")
    ]
    column_width = font_size * 1.2
    row_advance = max(font_size * 0.25, font_size * 1.15 + letter_spacing)
    return (
        columns,
        column_width,
        row_advance,
        max(1, len(columns)) * column_width,
        max([len(column) for column in columns] or [1]) * row_advance,
    )


def _render_vertical_glyph_sprite(
    grapheme,
    policy_kind,
    font,
    font_identity,
    font_size,
    fill,
    stroke_fill,
    stroke_width,
    bold=False,
):
    if not grapheme or grapheme.isspace():
        return None
    cache_key = (
        grapheme,
        policy_kind,
        str(font_identity or ""),
        int(font_size),
        tuple(fill),
        tuple(stroke_fill),
        int(stroke_width),
        bool(bold),
    )
    cached = _VERTICAL_GLYPH_SPRITE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    measure = ImageDraw.Draw(Image.new("RGBA", (1, 1), (0, 0, 0, 0)))
    bbox = measure.textbbox(
        (0, 0),
        grapheme,
        font=font,
        stroke_width=stroke_width,
    )
    width = max(1, bbox[2] - bbox[0])
    height = max(1, bbox[3] - bbox[1])
    bold_strength = max(1, round(font_size * 0.035)) if bold else 0
    padding = max(4, stroke_width * 2 + bold_strength + 3)
    sprite = Image.new(
        "RGBA",
        (width + padding * 2 + bold_strength, height + padding * 2 + bold_strength),
        (0, 0, 0, 0),
    )
    target = ImageDraw.Draw(sprite)
    origin_x = padding - bbox[0]
    origin_y = padding - bbox[1]
    offsets = ((0, 0),)
    if bold:
        offsets = tuple(
            (offset_x, offset_y)
            for offset_y in range(max(1, bold_strength // 2) + 1)
            for offset_x in range(bold_strength + 1)
        )
    for offset_x, offset_y in offsets:
        target.text(
            (origin_x + offset_x, origin_y + offset_y),
            grapheme,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
        )

    alpha_bounds = sprite.getchannel("A").getbbox()
    if not alpha_bounds:
        return None
    sprite = sprite.crop(alpha_bounds)
    if policy_kind == "rotate-clockwise":
        sprite = sprite.rotate(
            -90,
            expand=True,
            resample=Image.Resampling.BICUBIC,
        )

    _VERTICAL_GLYPH_SPRITE_CACHE[cache_key] = sprite
    if len(_VERTICAL_GLYPH_SPRITE_CACHE) > 512:
        _VERTICAL_GLYPH_SPRITE_CACHE.pop(next(iter(_VERTICAL_GLYPH_SPRITE_CACHE)))
    return sprite


def _draw_vertical_text_columns(
    local,
    element,
    font,
    font_identity,
    font_size,
    padding_x,
    padding_y,
    letter_spacing,
    fill,
    stroke_width,
    stroke_fill,
    bold=False,
):
    columns, column_width, row_advance, _, _ = _vertical_text_content_metrics(
        element.get("text"),
        font_size,
        letter_spacing,
    )
    right_to_left = str(element.get("writing") or "vertical") != "vertical-lr"
    decoration = ImageDraw.Draw(local)
    for column_index, graphemes in enumerate(columns):
        column_left = (
            local.width - padding_x - (column_index + 1) * column_width
            if right_to_left
            else padding_x + column_index * column_width
        )
        for row_index, grapheme in enumerate(graphemes):
            policy_kind, offset_x, offset_y = _vertical_grapheme_policy(grapheme)
            sprite = _render_vertical_glyph_sprite(
                grapheme,
                policy_kind,
                font,
                font_identity,
                font_size,
                fill,
                stroke_fill,
                stroke_width,
                bold,
            )
            if sprite is None:
                continue
            center_x = column_left + column_width / 2
            center_y = padding_y + row_index * row_advance + row_advance / 2
            draw_x = round(
                center_x - sprite.width / 2 + offset_x * column_width
            )
            draw_y = round(
                center_y - sprite.height / 2 + offset_y * row_advance
            )
            _paste_clipped(local, sprite, draw_x, draw_y)

        content_height = max(1, len(graphemes)) * row_advance
        top = padding_y
        bottom = padding_y + content_height
        line_width = max(1, round(font_size / 18))
        if element.get("underline"):
            underline_x = (
                column_left + column_width * 0.88
                if right_to_left
                else column_left + column_width * 0.12
            )
            decoration.line(
                (underline_x, top, underline_x, bottom),
                fill=fill,
                width=line_width,
            )
        if element.get("strikethrough"):
            strike_x = column_left + column_width * 0.5
            decoration.line(
                (strike_x, top, strike_x, bottom),
                fill=fill,
                width=line_width,
            )


def _paste_clipped(target, source, x, y):
    left = max(0, int(x))
    top = max(0, int(y))
    right = min(target.width, int(x) + source.width)
    bottom = min(target.height, int(y) + source.height)
    if left >= right or top >= bottom:
        return
    crop = source.crop((left - int(x), top - int(y), right - int(x), bottom - int(y)))
    target.alpha_composite(crop, (left, top))


def _tail_points(element, scale):
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    w = max(1.0, float(element.get("w", 1)) * scale)
    h = max(1.0, float(element.get("h", 1)) * scale)
    tail = str(element.get("tail") or "none")
    if tail == "none":
        return []
    tip_defaults = {
        "bottom-left": (0.05, 1.18),
        "bottom-right": (0.95, 1.18),
        "top-left": (0.05, -0.18),
        "top-right": (0.95, -0.18),
        "left": (-0.18, 0.50),
        "right": (1.18, 0.50),
    }
    default_tip_x, default_tip_y = tip_defaults.get(tail, (1.18, 0.50))
    tip_x = float(element.get("tail_tip_x", default_tip_x))
    tip_y = float(element.get("tail_tip_y", default_tip_y))
    dx = (tip_x - 0.5) * w
    dy = (tip_y - 0.5) * h
    length = max(1.0, math.hypot(dx, dy))
    perpendicular_x = -dy / length
    perpendicular_y = dx / length
    half_width = min(w, h) * 0.14
    points = [
        (0.5 + perpendicular_x * half_width / w, 0.5 + perpendicular_y * half_width / h),
        (0.5 - perpendicular_x * half_width / w, 0.5 - perpendicular_y * half_width / h),
        (tip_x, tip_y),
    ]
    flip_x = bool(element.get("flip_x"))
    flip_y = bool(element.get("flip_y"))
    points = [
        (x + w * (1.0 - px if flip_x else px), y + h * (1.0 - py if flip_y else py))
        for px, py in points
    ]
    return points


def _thought_tail_circles(element, scale):
    tail = str(element.get("tail") or "none")
    if tail == "none":
        return []
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    w = max(1.0, float(element.get("w", 1)) * scale)
    h = max(1.0, float(element.get("h", 1)) * scale)
    tip_x = float(element.get("tail_tip_x", 0.95 if "right" in tail else 0.05))
    tip_y = float(element.get("tail_tip_y", -0.18 if "top" in tail else 1.18 if "bottom" in tail else 0.5))
    side = str(element.get("tail_side") or ("top" if "top" in tail else "left" if tail == "left" else "right" if tail == "right" else "bottom"))
    if side == "top":
        base_x, base_y = max(0.2, min(0.8, tip_x)), 0.08
    elif side == "left":
        base_x, base_y = 0.08, max(0.2, min(0.8, tip_y))
    elif side == "right":
        base_x, base_y = 0.92, max(0.2, min(0.8, tip_y))
    else:
        base_x, base_y = max(0.2, min(0.8, tip_x)), 0.92
    flip_x, flip_y = bool(element.get("flip_x")), bool(element.get("flip_y"))
    circles = []
    for amount, radius in zip((0.43, 0.88), (0.072, 0.038)):
        px = base_x + (tip_x - base_x) * amount
        py = base_y + (tip_y - base_y) * amount
        if flip_x:
            px = 1.0 - px
        if flip_y:
            py = 1.0 - py
        circles.append((x + px * w, y + py * h, min(w, h) * radius))
    return circles


def _expanded_mask(mask, amount):
    expanded = mask
    remaining = max(0, int(amount))
    while remaining > 0:
        radius = min(15, remaining)
        expanded = expanded.filter(ImageFilter.MaxFilter(radius * 2 + 1))
        remaining -= radius
    return expanded


def _composite_color_mask(layer, mask, color, opacity=1.0):
    rgba = tuple(color) if isinstance(color, (tuple, list)) and len(color) == 4 else _rgba(color, "#111111")
    image = Image.new("RGBA", layer.size, rgba)
    alpha = mask.point(lambda value: int(value * rgba[3] / 255)) if rgba[3] < 255 else mask
    if opacity < 1:
        alpha = alpha.point(lambda value: int(value * opacity))
    image.putalpha(alpha)
    layer.alpha_composite(image)


def _basic_symbol_alpha(size, kind, element):
    width, height = size
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)

    def point(x, y):
        return int(round(x)), int(round(y))

    if kind == "circle":
        radius = min(width, height) * 0.38
        center_x, center_y = width / 2, height / 2
        draw.ellipse(
            (
                int(round(center_x - radius)),
                int(round(center_y - radius)),
                int(round(center_x + radius)),
                int(round(center_y + radius)),
            ),
            fill=255,
        )
    elif kind == "triangle":
        draw.polygon(
            [
                point(width / 2, height * 0.08),
                point(width * 0.92, height * 0.90),
                point(width * 0.08, height * 0.90),
            ],
            fill=255,
        )
    elif kind == "square":
        raw_skew = float(element.get("symbol_skew", 0) or 0)
        skew = width * 0.22 * max(-1.0, min(1.0, raw_skew / 50.0))
        draw.polygon(
            [
                point(width * 0.08 + skew, height * 0.08),
                point(width * 0.92 + skew, height * 0.08),
                point(width * 0.92 - skew, height * 0.92),
                point(width * 0.08 - skew, height * 0.92),
            ],
            fill=255,
        )
    else:
        raw_top_width = float(element.get("symbol_top_width", 100) or 100)
        top_width = max(0.2, min(1.8, raw_top_width / 100.0))
        top_half = min(width * 0.48, width * 0.42 * top_width)
        bottom_half = width * 0.27
        center_x = width / 2
        draw.polygon(
            [
                point(center_x - top_half, height * 0.08),
                point(center_x + top_half, height * 0.08),
                point(center_x + bottom_half, height * 0.92),
                point(center_x - bottom_half, height * 0.92),
            ],
            fill=255,
        )
    return mask


def _all_tail_point_sets(element, scale):
    if str(element.get("tail_style") or "pointed") == "dots":
        return []
    result = []
    main = _tail_points(element, scale)
    if main:
        result.append(main)
    for tail in element.get("extra_tails") or []:
        extra = dict(element)
        extra["tail"] = tail
        extra.pop("tail_tip_x", None)
        extra.pop("tail_tip_y", None)
        extra.pop("tail_side", None)
        points = _tail_points(extra, scale)
        if points:
            result.append(points)
    return result


def _cloud_path_points(double_cloud=False):
    lobe_count = 10 if double_cloud else 9
    base = 0.35 if double_cloud else 0.34
    orbit = 0.30 if double_cloud else 0.31
    radii = (0.15, 0.16, 0.15) if double_cloud else (0.16, 0.17, 0.15)
    circles = [(0.5, 0.5, base)]
    for index in range(lobe_count):
        angle = -math.pi / 2 + index * math.pi * 2 / lobe_count
        circles.append(
            (
                0.5 + math.cos(angle) * orbit,
                0.5 + math.sin(angle) * orbit * 0.78,
                radii[index % len(radii)],
            )
        )
    count = 44 if double_cloud else 40
    anchors = []
    for index in range(count):
        angle = -math.pi / 2 + index * math.pi * 2 / count
        dx, dy = math.cos(angle), math.sin(angle)
        far = 0.01
        for cx, cy, radius in circles:
            vx, vy = cx - 0.5, cy - 0.5
            projection = dx * vx + dy * vy
            discriminant = radius * radius - (vx * vx + vy * vy - projection * projection)
            if discriminant >= 0:
                far = max(far, projection + math.sqrt(discriminant))
        anchors.append((0.5 + dx * far, 0.5 + dy * far))

    path = []
    tension = 0.42
    for index, (px, py) in enumerate(anchors):
        previous = anchors[(index - 1) % count]
        following = anchors[(index + 1) % count]
        control_x = (following[0] - previous[0]) * tension / 6
        control_y = (following[1] - previous[1]) * tension / 6
        path.append(
            {
                "x": px,
                "y": py,
                "in_x": px - control_x,
                "in_y": py - control_y,
                "out_x": px + control_x,
                "out_y": py + control_y,
            }
        )
    return path


def _fixed_thought_cloud_path_points():
    """Return the stable, rounded thinking-cloud contour used by the preset."""
    return [
        {"x": 0.15, "y": 0.37142857, "in_x": 0.082, "in_y": 0.42285714, "out_x": 0.112, "out_y": 0.3},
        {"x": 0.225, "y": 0.19285714, "in_x": 0.145, "in_y": 0.20714286, "out_x": 0.27, "out_y": 0.13142857},
        {"x": 0.39, "y": 0.18, "in_x": 0.34, "in_y": 0.12285714, "out_x": 0.43, "out_y": 0.08285714},
        {"x": 0.585, "y": 0.16, "in_x": 0.525, "in_y": 0.06, "out_x": 0.64, "out_y": 0.1},
        {"x": 0.77, "y": 0.2, "in_x": 0.735, "in_y": 0.10857143, "out_x": 0.85, "out_y": 0.17142857},
        {"x": 0.855, "y": 0.35714286, "in_x": 0.9, "in_y": 0.26, "out_x": 0.93, "out_y": 0.40285714},
        {"x": 0.865, "y": 0.54571429, "in_x": 0.936, "in_y": 0.50714286, "out_x": 0.92, "out_y": 0.63142857},
        {"x": 0.785, "y": 0.70428571, "in_x": 0.87, "in_y": 0.73571429, "out_x": 0.765, "out_y": 0.8},
        {"x": 0.615, "y": 0.77142857, "in_x": 0.68, "in_y": 0.83285714, "out_x": 0.565, "out_y": 0.86714286},
        {"x": 0.43, "y": 0.79285714, "in_x": 0.475, "in_y": 0.87428571, "out_x": 0.365, "out_y": 0.84857143},
        {"x": 0.285, "y": 0.70714286, "in_x": 0.28, "in_y": 0.8, "out_x": 0.205, "out_y": 0.73714286},
        {"x": 0.157, "y": 0.57428571, "in_x": 0.13, "in_y": 0.66, "out_x": 0.083, "out_y": 0.53142857},
    ]


def _dialogue_value(element, keys, default):
    for key in keys:
        value = element.get(key)
        if value is not None and value != "":
            return value
    return default


@lru_cache(maxsize=16)
def _load_dialogue_asset(relative_path):
    root = _SHAPE_ASSET_ROOT.resolve()
    path = (root / PurePosixPath(str(relative_path or ""))).resolve()
    if root not in path.parents or not path.is_file():
        return None
    with Image.open(path) as source:
        return source.convert("RGBA")


def _draw_dialogue_bubble(layer, element, scale):
    """Render layered dialogue-box presets without tails or path editing."""
    draw = ImageDraw.Draw(layer)
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    w = max(1.0, float(element.get("w", 1)) * scale)
    h = max(1.0, float(element.get("h", 1)) * scale)
    style = str(element.get("dialogue_style") or "rpg").lower()
    asset = _load_dialogue_asset(element.get("dialogue_asset"))
    if asset is not None:
        resized = asset.resize(
            (max(1, int(round(w))), max(1, int(round(h)))),
            Image.Resampling.LANCZOS,
        )
        layer.alpha_composite(resized, (int(round(x)), int(round(y))))
        return
    outer_color = _rgba(_dialogue_value(element, ("dialogue_outer_color", "outer_color"), "#000000"), "#000000")
    border_color = _rgba(_dialogue_value(element, ("stroke", "dialogue_border_color", "border_color"), "#ffffff"), "#ffffff")
    fill_color = _rgba(_dialogue_value(element, ("fill", "dialogue_fill_color", "fill_color"), "#000000" if style == "rpg" else "#ffffff"), "#ffffff")
    outer_edge = max(0.0, float(_dialogue_value(element, ("dialogue_outer_edge", "outer_edge"), 5)) * scale)
    border_width = max(0.0, float(_dialogue_value(element, ("dialogue_border_width", "border_width", "stroke_width"), 4)) * scale)
    radius = max(0.0, float(_dialogue_value(element, ("dialogue_corner_radius", "corner_radius"), 20)) * scale)

    def rounded(left, top, right, bottom, corner, color):
        if right <= left or bottom <= top:
            return
        draw.rounded_rectangle(
            (int(round(left)), int(round(top)), int(round(right)), int(round(bottom))),
            radius=max(0, int(round(corner))),
            fill=color,
        )

    if style == "rpg":
        rounded(x, y, x + w, y + h, radius, outer_color)
        edge = min(outer_edge, min(w, h) / 4)
        rounded(x + edge, y + edge, x + w - edge, y + h - edge, max(0, radius - edge), border_color)
        inner = min(edge + border_width, min(w, h) / 3)
        rounded(x + inner, y + inner, x + w - inner, y + h - inner, max(0, radius - inner), fill_color)
        return

    rounded(x, y, x + w, y + h, radius, fill_color)
    if border_width > 0:
        draw.rounded_rectangle(
            (int(round(x)), int(round(y)), int(round(x + w)), int(round(y + h))),
            radius=max(0, int(round(radius))),
            outline=border_color,
            width=max(1, int(round(border_width))),
        )

    accent = border_color
    if style == "pink":
        for cx, cy, size in ((x + w * 0.14, y + h * 0.84, min(w, h) * 0.045), (x + w * 0.86, y + h * 0.16, min(w, h) * 0.04)):
            for index in range(5):
                angle = index * math.pi * 2 / 5 - math.pi / 2
                px = cx + math.cos(angle) * size * 0.72
                py = cy + math.sin(angle) * size * 0.72
                draw.ellipse((int(px - size * 0.45), int(py - size * 0.7), int(px + size * 0.45), int(py + size * 0.7)), fill=accent)
            draw.ellipse((int(cx - size * 0.18), int(cy - size * 0.18), int(cx + size * 0.18), int(cy + size * 0.18)), fill="#fff3a6")
    elif style == "blue":
        for cx, cy, size in ((0.13, 0.15, 0.018), (0.18, 0.12, 0.012), (0.86, 0.84, 0.02), (0.81, 0.88, 0.012)):
            radius_px = min(w, h) * size
            center_x, center_y = x + w * cx, y + h * cy
            draw.ellipse((int(center_x - radius_px), int(center_y - radius_px), int(center_x + radius_px), int(center_y + radius_px)), fill=accent)
    elif style == "ivory":
        line_width = max(1, int(min(w, h) * 0.008))
        points = ((x + w * 0.10, y + h * 0.86), (x + w * 0.14, y + h * 0.76), (x + w * 0.17, y + h * 0.72), (x + w * 0.22, y + h * 0.68))
        draw.line(points, fill=accent, width=line_width, joint="curve")
        for center_x, center_y, angle in ((x + w * 0.15, y + h * 0.77, -0.6), (x + w * 0.20, y + h * 0.69, 0.5)):
            radius_x, radius_y = w * 0.035, h * 0.015
            draw.ellipse((int(center_x - radius_x), int(center_y - radius_y), int(center_x + radius_x), int(center_y + radius_y)), outline=accent, width=line_width)


MERGE_MIN_OVERLAP_RATIO = 0.002
MAX_BODY_MASK_SIDE = 256


def _draw_bubble_body(draw, element, scale, x, y, w, h):
    box = (x, y, x + w, y + h)
    shape = str(element.get("shape") or "oval")
    path_points = element.get("path_points")
    if str(element.get("preset_id") or "") == "base-thought" and element.get("user_modified_path") is not True:
        path_points = _fixed_thought_cloud_path_points()
    elif (not isinstance(path_points, list) or len(path_points) < 3) and shape in ("cloud", "double_cloud"):
        path_points = _cloud_path_points(shape == "double_cloud")
    if isinstance(path_points, list) and len(path_points) >= 3:
        sampled = []
        for index, current in enumerate(path_points):
            following = path_points[(index + 1) % len(path_points)]
            p0 = (float(current.get("x", 0)), float(current.get("y", 0)))
            p1 = (float(current.get("out_x", p0[0])), float(current.get("out_y", p0[1])))
            p3 = (float(following.get("x", 0)), float(following.get("y", 0)))
            p2 = (float(following.get("in_x", p3[0])), float(following.get("in_y", p3[1])))
            for step in range(16):
                t = step / 16.0
                inverse = 1.0 - t
                px = inverse**3 * p0[0] + 3 * inverse**2 * t * p1[0] + 3 * inverse * t**2 * p2[0] + t**3 * p3[0]
                py = inverse**3 * p0[1] + 3 * inverse**2 * t * p1[1] + 3 * inverse * t**2 * p2[1] + t**3 * p3[1]
                if element.get("flip_x"):
                    px = 1.0 - px
                if element.get("flip_y"):
                    py = 1.0 - py
                sampled.append((x + px * w, y + py * h))
        draw.polygon(sampled, fill=255)
    elif shape == "rounded_rect":
        draw.rounded_rectangle(box, radius=int(min(w, h) * 0.18), fill=255)
    elif shape == "cloud":
        draw.rounded_rectangle(box, radius=int(min(w, h) * 0.35), fill=255)
        for cx, cy, rx, ry in (
            (x + w * 0.18, y + h * 0.45, w * 0.24, h * 0.30),
            (x + w * 0.40, y + h * 0.28, w * 0.27, h * 0.36),
            (x + w * 0.66, y + h * 0.32, w * 0.30, h * 0.38),
            (x + w * 0.84, y + h * 0.52, w * 0.22, h * 0.28),
        ):
            draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    elif shape == "spike":
        points = []
        count = 24
        cx, cy = x + w / 2, y + h / 2
        for index in range(count * 2):
            angle = -math.pi / 2 + index * math.pi / count
            outer = index % 2 == 0
            rx = w * (0.56 if outer else 0.46)
            ry = h * (0.56 if outer else 0.46)
            points.append((cx + math.cos(angle) * rx, cy + math.sin(angle) * ry))
        draw.polygon(points, fill=255)
    else:
        draw.ellipse(box, fill=255)


def _bubble_shape_masks(layer_size, element, scale):
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    w = max(1.0, float(element.get("w", 1)) * scale)
    h = max(1.0, float(element.get("h", 1)) * scale)
    tail_style = str(element.get("tail_style") or "pointed")
    mask = Image.new("L", layer_size, 0)
    draw = ImageDraw.Draw(mask)
    for tail_points in _all_tail_point_sets(element, scale):
        draw.polygon(tail_points, fill=255)
    if tail_style == "dots":
        for cx, cy, radius in _thought_tail_circles(element, scale):
            draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=255)
    body_mask = Image.new("L", layer_size, 0)
    _draw_bubble_body(ImageDraw.Draw(body_mask), element, scale, x, y, w, h)
    return ImageChops.lighter(mask, body_mask), body_mask


def _scale_layer_alpha(image, opacity):
    """Scale the alpha channel of a painted layer, like the Canvas globalAlpha."""
    if opacity >= 1:
        return image
    image.putalpha(image.getchannel("A").point(lambda value: int(value * opacity)))
    return image


def _paint_bubble_shadow(layer, mask, element, scale, opacity=1.0):
    if not bool(element.get("shadow_enabled")):
        return
    shadow_x = int(float(element.get("shadow_x", 0)) * scale)
    shadow_y = int(float(element.get("shadow_y", 0)) * scale)
    shadow_blur = max(0, int(float(element.get("shadow_blur", 0)) * scale))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(shadow_blur)) if shadow_blur else mask
    shadow_color = _rgba(element.get("shadow_color"), "#000000")
    shadow = Image.new("RGBA", layer.size, shadow_color)
    if shadow_color[3] < 255:
        shadow_alpha = shadow_mask.point(lambda value: int(value * shadow_color[3] / 255))
        shadow.putalpha(shadow_alpha)
    else:
        shadow.putalpha(shadow_mask)
    _scale_layer_alpha(shadow, opacity)
    _paste_clipped(layer, shadow, shadow_x, shadow_y)


def _paint_bubble_outline(layer, mask, element, scale, opacity=1.0):
    stroke_width = max(0, int(float(element.get("stroke_width", 4)) * scale))
    if stroke_width <= 0:
        return
    stroke = _rgba(element.get("stroke"), "#111111")
    fill = _rgba(element.get("fill"), "#ffffff")
    if str(element.get("stroke_style") or "solid") == "double":
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width * 2.35), stroke, opacity)
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width * 1.45), fill, opacity)
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width * 0.65), stroke, opacity)
    else:
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width), stroke, opacity)


def _paint_bubble_fill(layer, mask, element, opacity=1.0):
    fill = _rgba(element.get("fill"), "#ffffff")
    body = Image.new("RGBA", layer.size, fill)
    if fill[3] < 255:
        body_alpha = mask.point(lambda value: int(value * fill[3] / 255))
    else:
        body_alpha = mask
    if opacity < 1:
        body_alpha = body_alpha.point(lambda value: int(value * opacity))
    body.putalpha(body_alpha)
    layer.alpha_composite(body)


def _paint_bubble_decoration(layer, element, scale, opacity=1.0):
    decoration_style = element.get("decoration_style")
    stroke_width = max(0, int(float(element.get("stroke_width", 4)) * scale))
    if stroke_width <= 0:
        return
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    w = max(1.0, float(element.get("w", 1)) * scale)
    h = max(1.0, float(element.get("h", 1)) * scale)
    stroke = _rgba(element.get("stroke"), "#111111")
    if decoration_style == "overlap":
        decoration = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        decoration_draw = ImageDraw.Draw(decoration)
        controls = ((0.60, 0.19), (0.47, 0.34), (0.47, 0.68), (0.57, 0.84))
        points = []
        for index in range(33):
            t = index / 32.0
            inverse = 1.0 - t
            px = inverse**3 * controls[0][0] + 3 * inverse**2 * t * controls[1][0] + 3 * inverse * t**2 * controls[2][0] + t**3 * controls[3][0]
            py = inverse**3 * controls[0][1] + 3 * inverse**2 * t * controls[1][1] + 3 * inverse * t**2 * controls[2][1] + t**3 * controls[3][1]
            if element.get("flip_x"):
                px = 1.0 - px
            if element.get("flip_y"):
                py = 1.0 - py
            points.append((x + px * w, y + py * h))
        decoration_draw.line(points, fill=stroke, width=max(1, int(stroke_width * 1.5)), joint="curve")
        _scale_layer_alpha(decoration, opacity)
        layer.alpha_composite(decoration)
    elif decoration_style == "radiant":
        decoration = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        decoration_draw = ImageDraw.Draw(decoration)
        ray_count = 192
        for index in range(ray_count):
            wave_a = math.sin((index + 1) * 12.9898) * 0.5 + 0.5
            wave_b = math.sin((index + 1) * 78.233) * 0.5 + 0.5
            wave_c = math.sin((index + 1) * 37.719) * 0.5 + 0.5
            angle = -math.pi / 2 + index * math.pi * 2 / ray_count + (wave_c - 0.5) * 0.009
            inner = 1.0 + wave_a * 0.018
            outer = 1.05 + wave_b**2 * 0.18
            start_x = 0.5 + math.cos(angle) * 0.49 * inner
            start_y = 0.5 + math.sin(angle) * 0.49 * inner
            end_x = 0.5 + math.cos(angle) * 0.49 * outer
            end_y = 0.5 + math.sin(angle) * 0.49 * outer
            if element.get("flip_x"):
                start_x, end_x = 1.0 - start_x, 1.0 - end_x
            if element.get("flip_y"):
                start_y, end_y = 1.0 - start_y, 1.0 - end_y
            alpha = int(70 + wave_c * 125)
            ray_color = (stroke[0], stroke[1], stroke[2], min(stroke[3], alpha))
            decoration_draw.line(
                (x + start_x * w, y + start_y * h, x + end_x * w, y + end_y * h),
                fill=ray_color,
                width=max(1, int(stroke_width * (0.09 + wave_a * 0.18))),
            )
        _scale_layer_alpha(decoration, opacity)
        layer.alpha_composite(decoration)


def _bubble_merge_mode(layout):
    workspace = str(layout.get("active_workspace") or "")
    if workspace == "comic_layout":
        return "general"
    if workspace == "comic":
        return "comic"
    return "single"


def _bubble_panel_key(element, mode):
    if mode == "general":
        if element.get("general_comic_scope") != "panel":
            return "g:page"
        return f"g:{element.get('general_comic_panel_id') or ''}"
    if mode == "comic":
        if element.get("comic_scope") != "panel":
            return "c:page"
        stack = "below" if element.get("comic_stack") == "below_image" else "above"
        return f"c:{element.get('comic_panel_id') or ''}:{stack}"
    return "single"


def _is_merge_participant(element):
    return (
        element.get("type") in ("bubble", "shape")
        and element.get("visible") is not False
        and element.get("merge_overlap") is True
        and str(element.get("shape") or "") != "dialogue"
        and not element.get("dialogue_style")
    )


def _bubble_body_polygons(element, w, h):
    # Match BubbleMergeCore.bodyPolygons, independent of Pillow's rasterisation.
    path = element.get("path_points")
    if isinstance(path, list) and len(path) >= 3:
        points = []

        def sample(a, d, axis, t, u):
            start, end = float(a[axis]), float(d[axis])
            out, into = a.get(f"out_{axis}"), d.get(f"in_{axis}")
            return u*u*u*start + 3*u*u*t*(start if out is None else float(out)) + \
                3*u*t*t*(end if into is None else float(into)) + t*t*t*end

        for index, a in enumerate(path):
            d = path[(index + 1) % len(path)]
            for step in range(16):
                t = step / 16
                points.append((w * sample(a, d, "x", t, 1-t), h * sample(a, d, "y", t, 1-t)))
        return [points]

    def arc(cx, cy, rx, ry, start, turn, count):
        angles = [(start + turn * i / count) * math.pi * 2 for i in range(count)]
        return [(cx + rx * math.cos(angle), cy + ry * math.sin(angle)) for angle in angles]

    def rounded(fraction):
        radius = min(w, h) * fraction
        corners = [(w-radius, radius), (w-radius, h-radius), (radius, h-radius), (radius, radius)]
        points = []
        for i, (x, y) in enumerate(corners):
            for step in range(17):
                angle = (i - 1 + step / 16) * math.pi / 2
                points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
        return points

    shape = element.get("shape")
    if shape == "rounded_rect":
        return [rounded(.18)]
    if shape in ("cloud", "double_cloud"):
        return [rounded(.3), *[
            arc(w*x, h*y, w*rx, h*ry, 0, 1, 96)
            for x, y, rx, ry in ((.2,.45,.24,.3), (.43,.3,.28,.35), (.7,.35,.28,.36))
        ]]
    if shape == "spike":
        angles = [(i / 48 - .25) * math.pi * 2 for i in range(48)]
        return [[(w * (.5 + r * math.cos(angle)), h * (.5 + r * math.sin(angle)))
                 for i, angle in enumerate(angles) for r in [(.46 if i % 2 else .56)]]]
    return [arc(w/2, h/2, w/2, h/2, 0, 1, 96)]


def _bubble_body_geometry(element):
    x, y = float(element.get("x", 0)), float(element.get("y", 0))
    w, h = (max(1.0, float(element.get(key, 1))) for key in ("w", "h"))
    angle = float(element.get("rotation", 0) or 0) * math.pi / 180
    cos, sin = math.cos(angle), math.sin(angle)
    flip_x = -1 if element.get("flip_x") else 1
    flip_y = -1 if element.get("flip_y") else 1

    def transform(px, py):
        dx, dy = (px - w/2) * flip_x, (py - h/2) * flip_y
        return x + w/2 + dx*cos - dy*sin, y + h/2 + dx*sin + dy*cos

    polygons = [[transform(*point) for point in path] for path in _bubble_body_polygons(element, w, h)]
    polygons = [path for path in polygons if all(math.isfinite(x) and math.isfinite(y) for x, y in path)]
    if not polygons:
        return [], 0
    xs, ys = zip(*(point for path in polygons for point in path))
    return polygons, max(max(xs)-min(xs), max(ys)-min(ys))


def _bubble_body_mask(geometry, ratio):
    paths, _span = geometry
    if not ratio or not paths:
        return 0, 0, [], 0

    def snap(n):
        grid = n * ratio
        return math.floor(grid * 4096 + .5) / 4096 if abs(grid) < 2**53 else grid

    polygons = [[(snap(x), snap(y)) for x, y in path] for path in paths]
    edges = [(a, b) for path in polygons for a, b in zip(path, path[1:] + path[:1]) if a[1] != b[1]]
    ys = [point[1] for path in polygons for point in path]
    top, bottom = math.ceil(min(ys) - .5), math.ceil(max(ys) - .5)
    if max(abs(top), abs(bottom)) >= 2**53:
        return 0, 0, [], 0
    rows, area = [], 0
    for row in range(top, bottom):
        y = row + .5
        crossings = []
        for (ax, ay), (bx, by) in edges:
            if not min(ay, by) <= y < max(ay, by):
                continue
            x = ax + (bx-ax) * (y-ay) / (by-ay)
            cell = math.ceil(math.floor(x * 4096 + .5) / 4096 - .5)
            crossings.append((cell, 1 if by > ay else -1))
        spans, start, winding = [], 0, 0
        for end, direction in sorted(crossings, key=lambda crossing: crossing[0]):
            if winding and end > start:
                spans.append((start, end))
                area += end - start
            start = end
            winding += direction
        rows.append(spans)
    return top, bottom, rows, area


def _masks_overlap(first, second):
    first_top, first_bottom, first_rows, first_area = first
    second_top, second_bottom, second_rows, second_area = second
    smaller = min(first_area, second_area)
    if not smaller:
        return False
    common = 0
    for row in range(max(first_top, second_top), min(first_bottom, second_bottom)):
        a, b = first_rows[row - first_top], second_rows[row - second_top]
        i = j = 0
        while i < len(a) and j < len(b):
            common += max(0, min(a[i][1], b[j][1]) - max(a[i][0], b[j][0]))
            if a[i][1] < b[j][1]:
                i += 1
            else:
                j += 1
        if common / smaller >= MERGE_MIN_OVERLAP_RATIO:
            return True
    return False


def _bubble_merge_groups(elements, mode):
    participants = [element for element in elements if _is_merge_participant(element)]
    if len(participants) < 2:
        return {}
    geometries = {id(element): _bubble_body_geometry(element) for element in participants}
    panel_keys = {id(element): _bubble_panel_key(element, mode) for element in participants}
    largest_by_panel = {}
    for element_id, (_, span) in geometries.items():
        panel = panel_keys[element_id]
        largest_by_panel[panel] = max(largest_by_panel.get(panel, 1.0), span + 4)
    # Match the Canvas sampling grid for each set of bubbles that can merge.
    masks = {
        element_id: _bubble_body_mask(geometry, min(1.0, MAX_BODY_MASK_SIDE / largest_by_panel[panel_keys[element_id]]))
        for element_id, geometry in geometries.items()
    }
    parent = {id(element): id(element) for element in participants}
    position = {id(element): index for index, element in enumerate(participants)}

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for index, first in enumerate(participants):
        for second in participants[index + 1:]:
            if panel_keys[id(first)] != panel_keys[id(second)]:
                continue
            if not _masks_overlap(masks[id(first)], masks[id(second)]):
                continue
            root_a, root_b = find(id(first)), find(id(second))
            if root_a == root_b:
                continue
            if position[root_a] < position[root_b]:
                parent[root_b] = root_a
            else:
                parent[root_a] = root_b
    members = {}
    for element in participants:
        members.setdefault(find(id(element)), []).append(element)
    groups = {}
    stack = {id(element): index for index, element in enumerate(elements)}
    for group in members.values():
        if len(group) < 2:
            continue
        head = group[0]
        member_ids = {id(element) for element in group}
        between = elements[stack[id(head)]+1:stack[id(group[-1])]]
        interleaved = any(element.get("visible") is not False and id(element) not in member_ids for element in between)
        pieces = {}
        for element in group:
            groups[id(element)] = {
                "parent": head, "is_first": element is head, "members": group,
                "interleaved": interleaved, "pieces": pieces,
            }
    return groups


def _rotated_bubble_mask(layer_size, element, scale):
    mask, _body_mask = _bubble_shape_masks(layer_size, element, scale)
    rotation = float(element.get("rotation", 0) or 0)
    if not rotation % 360:
        return mask
    center = (
        (float(element.get("x", 0)) + float(element.get("w", 1)) / 2) * scale,
        (float(element.get("y", 0)) + float(element.get("h", 1)) / 2) * scale,
    )
    return mask.rotate(-rotation, resample=Image.Resampling.BICUBIC, center=center, expand=False)


def _draw_bubble_group_member(layer, element, group, scale):
    parent = group["parent"]
    rotation = float(element.get("rotation", 0) or 0)
    opacity = max(0.0, min(1.0, float(parent.get("opacity", 1))))
    if group["is_first"]:
        union = _rotated_bubble_mask(layer.size, element, scale)
        child_masks = []
        for member in group["members"][1:]:
            mask = _rotated_bubble_mask(layer.size, member, scale)
            union = ImageChops.lighter(union, mask)
            if group["interleaved"]:
                child_masks.append((member, mask))
        _paint_bubble_shadow(layer, union, parent, scale)
        _paint_bubble_outline(layer, union, parent, scale)
        _paint_bubble_fill(layer, union, parent)
        _scale_layer_alpha(layer, opacity)
        # As in Canvas, partition only for groups with intervening layers.
        alpha = layer.getchannel("A")
        for member, mask in reversed(child_masks):
            ownership = mask.point(lambda value: 255 if value >= 128 else 0)
            piece = layer.copy()
            piece.putalpha(ImageChops.multiply(alpha,ownership))
            alpha = ImageChops.multiply(alpha,ImageChops.invert(ownership))
            group["pieces"][id(member)] = piece
        if child_masks:
            layer.putalpha(alpha)
    else:
        piece = group["pieces"].pop(id(element),None)
        if piece is not None:
            layer.alpha_composite(piece)
    if rotation % 360:
        decoration = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        _paint_bubble_decoration(decoration, element, scale, opacity)
        center = (
            (float(element.get("x", 0)) + float(element.get("w", 1)) / 2) * scale,
            (float(element.get("y", 0)) + float(element.get("h", 1)) / 2) * scale,
        )
        layer.alpha_composite(
            decoration.rotate(-rotation, resample=Image.Resampling.BICUBIC, center=center, expand=False)
        )
    else:
        _paint_bubble_decoration(layer, element, scale, opacity)


def _draw_bubble(layer, element, scale):
    if str(element.get("shape") or "") == "dialogue" or element.get("dialogue_style"):
        _draw_dialogue_bubble(layer, element, scale)
        return
    mask, _body_mask = _bubble_shape_masks(layer.size, element, scale)
    _paint_bubble_shadow(layer, mask, element, scale)
    _paint_bubble_outline(layer, mask, element, scale)
    _paint_bubble_fill(layer, mask, element)
    _paint_bubble_decoration(layer, element, scale)


def _apply_element_opacity(layer, element):
    opacity = max(0.0, min(1.0, float(element.get("opacity", 1))))
    if opacity < 1:
        layer.putalpha(layer.getchannel("A").point(lambda value: int(value * opacity)))
    return layer

def _draw_text_layer(layer, element, default_font_path, scale):
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    box_w = max(1.0, float(element.get("w", 1)) * scale)
    box_h = max(1.0, float(element.get("h", 1)) * scale)
    font_scale_x = max(0.1, min(5.0, float(element.get("font_scale_x", 100)) / 100.0))
    font_scale_y = max(0.1, min(5.0, float(element.get("font_scale_y", 100)) / 100.0))
    logical_box_w = box_w / font_scale_x
    logical_box_h = box_h / font_scale_y
    size = max(1, int(float(element.get("font_size", 48)) * scale))
    font_identity = element.get("font_path") or _font_path_from_id(str(element.get("font_id") or "")) or default_font_path
    font = _font(font_identity, size)
    text = str(element.get("text") or "")
    writing = str(element.get("writing") or "horizontal")
    color = _rgba(element.get("color"), "#111111")
    stroke_color = _rgba(element.get("stroke_color"), "#ffffff")
    stroke_width = max(0, int(float(element.get("stroke_width", 0)) * scale))
    shadow_x = int(float(element.get("shadow_x", 0)) * scale)
    shadow_y = int(float(element.get("shadow_y", 0)) * scale)
    shadow_blur = max(0, int(float(element.get("shadow_blur", 0)) * scale))
    shadow_color = _rgba(element.get("shadow_color"), "#000000")
    shadow_enabled = bool(element.get("shadow_enabled", shadow_x or shadow_y or shadow_blur))
    bold = bool(element.get("bold"))
    if "tracking" in element:
        try:
            tracking = math.floor(float(element.get("tracking", 0)) + 0.5)
        except (TypeError, ValueError):
            tracking = 0
        tracking = max(-200, min(500, tracking))
        letter_spacing = size * tracking / 1000.0
    else:
        letter_spacing = float(element.get("letter_spacing", 0)) * scale
    letter_spacing = max(-size * 0.8, letter_spacing)
    measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    local_shadow_x = int(round(shadow_x / font_scale_x))
    local_shadow_y = int(round(shadow_y / font_scale_y))
    local_shadow_blur = max(0, int(round(shadow_blur / math.sqrt(font_scale_x * font_scale_y))))
    padding_x = max(
        4 / font_scale_x,
        stroke_width * 2 + (max(abs(local_shadow_x), local_shadow_blur) if shadow_enabled else 0),
    )
    padding_y = max(
        4 / font_scale_y,
        stroke_width * 2 + (max(abs(local_shadow_y), local_shadow_blur) if shadow_enabled else 0),
    )

    if writing.startswith("vertical"):
        _, _, _, content_w, content_h = _vertical_text_content_metrics(
            text,
            size,
            letter_spacing,
        )
        local = Image.new(
            "RGBA",
            (
                max(int(round(logical_box_w)), int(round(content_w + padding_x * 2))),
                max(int(round(logical_box_h)), int(round(content_h + padding_y * 2))),
            ),
            (0, 0, 0, 0),
        )
        _draw_vertical_text_columns(
            local,
            element,
            font,
            font_identity,
            size,
            padding_x,
            padding_y,
            letter_spacing,
            color,
            stroke_width,
            stroke_color,
            bold,
        )
    else:
        wrap = bool(element.get("wrap", False))
        lines = _wrap_lines(measure, text, font, max(1, logical_box_w - padding_x * 2), letter_spacing) if wrap else text.split("\n")
        line_height = max(1, int(round(size * 1.2)))
        content_w = max([_spaced_text_width(measure, line, font, letter_spacing) for line in lines] or [1])
        content_h = line_height * max(1, len(lines))
        local = Image.new(
            "RGBA",
            (
                max(int(round(logical_box_w)), int(round(content_w + padding_x * 2))),
                max(int(round(logical_box_h)), int(round(content_h + padding_y * 2))),
            ),
            (0, 0, 0, 0),
        )
        draw = ImageDraw.Draw(local)
        align = str(element.get("align") or "center")
        y_cursor = padding_y
        for line in lines:
            line_w = _spaced_text_width(measure, line, font, letter_spacing)
            if align == "left":
                draw_x = padding_x
            elif align == "right":
                draw_x = local.width - padding_x - line_w
            else:
                draw_x = (local.width - line_w) / 2
            _draw_spaced_text(draw, draw_x, y_cursor, line, font, color, stroke_width, stroke_color, letter_spacing, bold)
            if element.get("underline") or element.get("strikethrough"):
                deco = color
                line_width = max(1, int(size / 18))
                if element.get("underline"):
                    draw.line((draw_x, y_cursor + size, draw_x + line_w, y_cursor + size), fill=deco, width=line_width)
                if element.get("strikethrough"):
                    mid = y_cursor + size * 0.55
                    draw.line((draw_x, mid, draw_x + line_w, mid), fill=deco, width=line_width)
            y_cursor += line_height

    if shadow_enabled and (local_shadow_x or local_shadow_y or local_shadow_blur):
        shadow = Image.new("RGBA", local.size, (0, 0, 0, 0))
        shadow_alpha = local.getchannel("A")
        shadow_colored = Image.new("RGBA", local.size, shadow_color)
        shadow_colored.putalpha(shadow_alpha)
        if local_shadow_blur:
            shadow_colored = shadow_colored.filter(ImageFilter.GaussianBlur(local_shadow_blur))
        _paste_clipped(shadow, shadow_colored, local_shadow_x, local_shadow_y)
        local = Image.alpha_composite(shadow, local)

    if element.get("italic"):
        shear = max(1, int(local.height * 0.18))
        local = local.transform(
            (local.width + shear, local.height),
            Image.Transform.AFFINE,
            (1, -0.18, shear, 0, 1, 0),
            resample=Image.Resampling.BICUBIC,
        )

    scaled_size = (
        max(1, int(round(local.width * font_scale_x))),
        max(1, int(round(local.height * font_scale_y))),
    )
    if scaled_size != local.size:
        local = local.resize(scaled_size, Image.Resampling.LANCZOS)

    rotation = float(element.get("rotation", 0) or 0)
    if rotation % 360:
        local = local.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)

    paste_x = int(round(x + box_w / 2 - local.width / 2))
    paste_y = int(round(y + box_h / 2 - local.height / 2))
    opacity = max(0.0, min(1.0, float(element.get("opacity", 1))))
    if opacity < 1:
        alpha = local.getchannel("A").point(lambda value: int(value * opacity))
        local.putalpha(alpha)
    _paste_clipped(layer, local, paste_x, paste_y)


def _draw_sfx_stamp(layer, element, scale):
    asset_id = str(element.get("asset_id") or "")
    user_asset_id = str(element.get("user_asset_id") or "").removeprefix("user:")
    symbol_kind = _BASIC_SYMBOL_KINDS.get(asset_id)
    box_w = max(1, int(round(float(element.get("w", 1)) * scale)))
    box_h = max(1, int(round(float(element.get("h", 1)) * scale)))
    if symbol_kind:
        alpha = _basic_symbol_alpha((box_w, box_h), symbol_kind, element)
        source = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    else:
        user_asset_path = resolve_user_asset_path(user_asset_id) if user_asset_id else None
        asset_path = str(user_asset_path) if user_asset_path else _sfx_asset_path(asset_id)
        if not asset_path or not os.path.isfile(asset_path):
            return
        with Image.open(asset_path) as source_image:
            source = source_image.convert("RGBA").resize((box_w, box_h), Image.Resampling.LANCZOS)

    dynamic_mask = bool(element.get("mask_mode")) or next((item.get("mask") for item in get_sfx_asset_catalog().get("items", []) if item.get("id") == asset_id), False)
    outline_width = max(0, int(round(float(element.get("stroke_width", 3 if dynamic_mask else 0)) * scale)))
    if symbol_kind or asset_id in _MASK_SFX_ASSETS or dynamic_mask:
        if not symbol_kind:
            alpha = source.getchannel("A")
        styled = Image.new("RGBA", source.size, (0, 0, 0, 0))
        if outline_width:
            outline_mask = _expanded_mask(alpha, outline_width)
            _composite_color_mask(styled, outline_mask, _rgba(element.get("stroke"), "#111111"))
        _composite_color_mask(styled, alpha, _rgba(element.get("fill"), "#ffffff"))
        source = styled
    elif outline_width:
        source_alpha = source.getchannel("A")
        padded_size = (source.width + outline_width * 2, source.height + outline_width * 2)
        padded_alpha = Image.new("L", padded_size, 0)
        padded_alpha.paste(source_alpha, (outline_width, outline_width))
        outlined = Image.new("RGBA", padded_size, (0, 0, 0, 0))
        _composite_color_mask(outlined, _expanded_mask(padded_alpha, outline_width), _rgba(element.get("stroke"), "#111111"))
        outlined.alpha_composite(source, (outline_width, outline_width))
        source = outlined

    if element.get("flip_x"):
        source = source.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if element.get("flip_y"):
        source = source.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    shadow_enabled = bool(element.get("shadow_enabled"))
    glow_enabled = bool(element.get("glow_enabled"))
    shadow_x = int(round(float(element.get("shadow_x", 0)) * scale))
    shadow_y = int(round(float(element.get("shadow_y", 0)) * scale))
    shadow_blur = max(0, int(round(float(element.get("shadow_blur", 0)) * scale)))
    glow_blur = max(0, float(element.get("glow_blur", 0) or 0) * scale)
    glow_spread = max(0, float(element.get("glow_spread", 0) or 0) * scale)
    shadow_padding = max(abs(shadow_x), abs(shadow_y), shadow_blur * 2) + 2 if shadow_enabled else 0
    glow_padding = int(math.ceil(glow_blur * 3 + glow_spread)) + 2 if glow_enabled else 0
    padding = max(shadow_padding, glow_padding)
    local = Image.new("RGBA", (source.width + padding * 2, source.height + padding * 2), (0, 0, 0, 0))

    if glow_enabled:
        glow_mask = Image.new("L", local.size, 0)
        glow_mask.paste(source.getchannel("A"), (padding, padding))
        spread_radius = min(63, int(round(glow_spread)))
        if spread_radius > 0:
            glow_mask = glow_mask.filter(ImageFilter.MaxFilter(spread_radius * 2 + 1))
        if glow_blur > 0:
            glow_mask = glow_mask.filter(ImageFilter.GaussianBlur(glow_blur))
        glow_color = _effect_rgba(
            element.get("glow_color"),
            "#ffffff",
            element.get("glow_opacity", 0.75),
        )
        glow_alpha_value = glow_color[3]
        glow = Image.new("RGBA", local.size, glow_color)
        glow.putalpha(glow_mask.point(lambda value: int(value * glow_alpha_value / 255)))
        local.alpha_composite(glow)

    if shadow_enabled:
        shadow_alpha = source.getchannel("A")
        if shadow_blur:
            shadow_alpha = shadow_alpha.filter(ImageFilter.GaussianBlur(shadow_blur))
        shadow_color = _rgba(element.get("shadow_color"), "#000000")
        if shadow_color[3] < 255:
            shadow_alpha = shadow_alpha.point(lambda value: int(value * shadow_color[3] / 255))
        shadow = Image.new("RGBA", source.size, shadow_color)
        shadow.putalpha(shadow_alpha)
        local.alpha_composite(shadow, (padding + shadow_x, padding + shadow_y))

    local.alpha_composite(source, (padding, padding))
    opacity = max(0.0, min(1.0, float(element.get("opacity", 1))))
    if opacity < 1:
        local.putalpha(local.getchannel("A").point(lambda value: int(value * opacity)))

    rotation = float(element.get("rotation", 0) or 0)
    if rotation % 360:
        local = local.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)

    center_x = (float(element.get("x", 0)) + float(element.get("w", 1)) / 2) * scale
    center_y = (float(element.get("y", 0)) + float(element.get("h", 1)) / 2) * scale
    paste_x = int(round(center_x - local.width / 2))
    paste_y = int(round(center_y - local.height / 2))
    _paste_clipped(layer, local, paste_x, paste_y)


def _frame_bounds(element, canvas_width, canvas_height):
    fit_to_canvas = bool(element.get("fit_to_canvas", False))
    if not fit_to_canvas:
        return (
            float(element.get("x", 0) or 0),
            float(element.get("y", 0) or 0),
            max(1.0, float(element.get("w", canvas_width) or canvas_width)),
            max(1.0, float(element.get("h", canvas_height) or canvas_height)),
            False,
        )
    inset = float(element.get("frame_inset", 0) or 0)
    maximum_inset = max(0.0, min(float(canvas_width), float(canvas_height)) / 2.0 - 0.5)
    inset = max(-maximum_inset, min(maximum_inset, inset))
    return (
        inset,
        inset,
        max(1.0, float(canvas_width) - inset * 2.0),
        max(1.0, float(canvas_height) - inset * 2.0),
        True,
    )


def _frame_slice_pixels(slice_data, source_width, source_height):
    data = slice_data if isinstance(slice_data, dict) else {}
    units = str(data.get("units") or "px").lower()

    def value(key, dimension, fallback):
        raw = data.get(key, fallback)
        try:
            number = float(raw)
        except (TypeError, ValueError):
            number = fallback
        if units == "ratio":
            number *= dimension
        return max(1, min(dimension // 2 - 1, int(round(number))))

    return (
        value("left", source_width, 150),
        value("top", source_height, 150),
        value("right", source_width, 150),
        value("bottom", source_height, 150),
    )


def _edge_repeat_layout(box_width, box_height, part_sizes, part_scale, layout=None):
    """Return un-stretched edge/corner placements for an edge-repeat frame."""
    required = {
        "corner_tl", "corner_tr", "corner_bl", "corner_br",
        "edge_top", "edge_bottom", "edge_left", "edge_right",
    }
    if not required.issubset(part_sizes):
        return []

    box_width = max(1.0, float(box_width))
    box_height = max(1.0, float(box_height))
    part_scale = max(0.001, float(part_scale))
    layout = layout if isinstance(layout, dict) else {}
    minimum_tiles = max(0, min(512, int(layout.get("minimum_tiles", 1) or 0)))
    maximum_tiles = max(1, min(512, int(layout.get("maximum_tiles", 64) or 64)))

    def source_size(key):
        width, height = part_sizes[key]
        return max(1.0, float(width)), max(1.0, float(height))

    tl_w, tl_h = source_size("corner_tl")
    tr_w, tr_h = source_size("corner_tr")
    bl_w, bl_h = source_size("corner_bl")
    br_w, br_h = source_size("corner_br")
    fit_limits = [
        box_width / max(1.0, tl_w + tr_w),
        box_width / max(1.0, bl_w + br_w),
        box_height / max(1.0, tl_h + bl_h),
        box_height / max(1.0, tr_h + br_h),
    ]
    part_scale = min(part_scale, *fit_limits)

    scaled = {
        key: (max(1.0, width * part_scale), max(1.0, height * part_scale))
        for key, (width, height) in part_sizes.items()
    }
    placements = []

    def repeat_horizontal(key, start, end, y):
        tile_w, tile_h = scaled[key]
        available = end - start
        if available <= 0 or tile_w > available:
            return
        natural_count = int(available // tile_w)
        if natural_count < max(1, minimum_tiles):
            return
        count = min(natural_count, maximum_tiles)
        gap = max(0.0, (available - count * tile_w) / (count + 1))
        for index in range(count):
            placements.append((key, start + gap + index * (tile_w + gap), y, tile_w, tile_h))

    def repeat_vertical(key, start, end, x):
        tile_w, tile_h = scaled[key]
        available = end - start
        if available <= 0 or tile_h > available:
            return
        natural_count = int(available // tile_h)
        if natural_count < max(1, minimum_tiles):
            return
        count = min(natural_count, maximum_tiles)
        gap = max(0.0, (available - count * tile_h) / (count + 1))
        for index in range(count):
            placements.append((key, x, start + gap + index * (tile_h + gap), tile_w, tile_h))

    tl = scaled["corner_tl"]
    tr = scaled["corner_tr"]
    bl = scaled["corner_bl"]
    br = scaled["corner_br"]
    repeat_horizontal("edge_top", tl[0], box_width - tr[0], 0)
    bottom_height = scaled["edge_bottom"][1]
    repeat_horizontal("edge_bottom", bl[0], box_width - br[0], box_height - bottom_height)
    repeat_vertical("edge_left", tl[1], box_height - bl[1], 0)
    right_width = scaled["edge_right"][0]
    repeat_vertical("edge_right", tr[1], box_height - br[1], box_width - right_width)

    placements.extend(
        [
            ("corner_tl", 0, 0, tl[0], tl[1]),
            ("corner_tr", box_width - tr[0], 0, tr[0], tr[1]),
            ("corner_bl", 0, box_height - bl[1], bl[0], bl[1]),
            ("corner_br", box_width - br[0], box_height - br[1], br[0], br[1]),
        ]
    )
    return placements


def _draw_edge_repeat_frame(local, preset, frame_scale):
    part_sources = preset.get("parts") if isinstance(preset.get("parts"), dict) else {}
    part_images = {}
    for key, asset_src in part_sources.items():
        path = _frame_asset_path(asset_src)
        if not path or not os.path.exists(path):
            return False
        image = _load_cached_rgba(path)
        if image is None:
            return False
        part_images[key] = image

    source_size = preset.get("source_size") if isinstance(preset.get("source_size"), dict) else {}
    native_short_side = max(
        1.0,
        min(float(source_size.get("width", 1024) or 1024), float(source_size.get("height", 1536) or 1536)),
    )
    part_scale = min(local.width, local.height) / native_short_side * frame_scale
    placements = _edge_repeat_layout(
        local.width,
        local.height,
        {key: image.size for key, image in part_images.items()},
        part_scale,
        preset.get("layout"),
    )
    if not placements:
        return False
    for key, x, y, width, height in placements:
        image = part_images[key]
        draw_size = (max(1, int(round(width))), max(1, int(round(height))))
        if image.size != draw_size:
            image = image.resize(draw_size, Image.Resampling.LANCZOS)
        _paste_clipped(local, image, int(round(x)), int(round(y)))
    return True



def _decorated_border_layout(box_width, box_height, part_sizes, edge_sequences, part_scale, layout=None, filler_sequences=None):
    """Place independent corner/edge decorations without stretching them."""
    box_width = max(1.0, float(box_width))
    box_height = max(1.0, float(box_height))
    part_scale = max(0.001, float(part_scale))
    layout = layout if isinstance(layout, dict) else {}
    corner_scale = part_scale * max(0.05, float(layout.get("corner_scale", 1) or 1))
    edge_scale = part_scale * max(0.05, float(layout.get("edge_scale", 0.72) or 0.72))
    corner_keys = ("corner_tl", "corner_tr", "corner_bl", "corner_br")
    corners = {
        key: (max(1.0, part_sizes[key][0] * corner_scale), max(1.0, part_sizes[key][1] * corner_scale))
        for key in corner_keys if key in part_sizes
    }
    for key in corner_keys:
        corners.setdefault(key, (0.0, 0.0))
    fit = min(
        1.0,
        box_width / max(1.0, corners["corner_tl"][0] + corners["corner_tr"][0]),
        box_width / max(1.0, corners["corner_bl"][0] + corners["corner_br"][0]),
        box_height / max(1.0, corners["corner_tl"][1] + corners["corner_bl"][1]),
        box_height / max(1.0, corners["corner_tr"][1] + corners["corner_br"][1]),
    )
    if fit < 1.0:
        corners = {key: (width * fit, height * fit) for key, (width, height) in corners.items()}
        edge_scale *= fit

    placements = []
    for key, x, y in (
        ("corner_tl", 0.0, 0.0),
        ("corner_tr", box_width - corners["corner_tr"][0], 0.0),
        ("corner_bl", 0.0, box_height - corners["corner_bl"][1]),
        ("corner_br", box_width - corners["corner_br"][0], box_height - corners["corner_br"][1]),
    ):
        width, height = corners[key]
        if width > 0 and height > 0:
            placements.append((key, x, y, width, height))

    def place_edge(side, sequence, start, end, scale_factor):
        ids = [item_id for item_id in sequence if item_id in part_sizes]
        if not ids:
            return
        sizes = [(max(1.0, part_sizes[item_id][0] * scale_factor), max(1.0, part_sizes[item_id][1] * scale_factor)) for item_id in ids]
        horizontal = side in {"top", "bottom"}
        available = max(0.0, end - start)
        primary_total = sum(size[0] if horizontal else size[1] for size in sizes)
        if available <= 0 or primary_total <= 0:
            return
        shrink = min(1.0, available / primary_total)
        if shrink < 1.0:
            sizes = [(width * shrink, height * shrink) for width, height in sizes]
            primary_total *= shrink
        gap = max(0.0, (available - primary_total) / (len(ids) + 1))
        cursor = start + gap
        for item_id, (draw_width, draw_height) in zip(ids, sizes):
            if side == "top":
                x, y = cursor, 0.0
                cursor += draw_width + gap
            elif side == "bottom":
                x, y = cursor, box_height - draw_height
                cursor += draw_width + gap
            elif side == "left":
                x, y = 0.0, cursor
                cursor += draw_height + gap
            else:
                x, y = box_width - draw_width, cursor
                cursor += draw_height + gap
            placements.append((item_id, x, y, draw_width, draw_height))

    sequences = edge_sequences if isinstance(edge_sequences, dict) else {}
    place_edge("top", sequences.get("top", []), corners["corner_tl"][0], box_width - corners["corner_tr"][0], edge_scale)
    place_edge("bottom", sequences.get("bottom", []), corners["corner_bl"][0], box_width - corners["corner_br"][0], edge_scale)
    place_edge("left", sequences.get("left", []), corners["corner_tl"][1], box_height - corners["corner_bl"][1], edge_scale)
    place_edge("right", sequences.get("right", []), corners["corner_tr"][1], box_height - corners["corner_br"][1], edge_scale)
    fillers = filler_sequences if isinstance(filler_sequences, dict) else {}
    filler_scale = edge_scale * max(0.05, float(layout.get("filler_scale", 0.42) or 0.42))
    place_edge("top", fillers.get("top", []), corners["corner_tl"][0], box_width - corners["corner_tr"][0], filler_scale)
    place_edge("bottom", fillers.get("bottom", []), corners["corner_bl"][0], box_width - corners["corner_br"][0], filler_scale)
    place_edge("left", fillers.get("left", []), corners["corner_tl"][1], box_height - corners["corner_bl"][1], filler_scale)
    place_edge("right", fillers.get("right", []), corners["corner_tr"][1], box_height - corners["corner_br"][1], filler_scale)
    return placements


def _rounded_rectangle_polyline(width, height, inset, radius, arc_steps=14):
    inset = max(0.0, float(inset))
    left, top = inset, inset
    right, bottom = max(left, float(width) - inset), max(top, float(height) - inset)
    radius = max(0.0, min(float(radius), (right - left) / 2.0, (bottom - top) / 2.0))
    if radius <= 0:
        return [(left, top), (right, top), (right, bottom), (left, bottom), (left, top)]
    points = []
    centers = [
        (right - radius, top + radius, -math.pi / 2, 0),
        (right - radius, bottom - radius, 0, math.pi / 2),
        (left + radius, bottom - radius, math.pi / 2, math.pi),
        (left + radius, top + radius, math.pi, math.pi * 1.5),
    ]
    for center_x, center_y, start, end in centers:
        for index in range(arc_steps + 1):
            angle = start + (end - start) * index / arc_steps
            points.append((center_x + math.cos(angle) * radius, center_y + math.sin(angle) * radius))
    points.append(points[0])
    return points


def _draw_patterned_polyline(draw, points, fill, width, style, dash=None):
    width = max(1, int(round(width)))
    if style == "solid":
        draw.line(points, fill=fill, width=width, joint="curve")
        return
    dash = [max(0.1, float(value)) for value in (dash or [])]
    if len(dash) < 2:
        dash = [max(1.0, width * (0.25 if style == "dotted" else 2.4)), max(1.0, width * 2.2)]
    pattern_index = 0
    remaining = dash[0]
    on = True
    for start, end in zip(points, points[1:]):
        x0, y0 = start
        x1, y1 = end
        dx, dy = x1 - x0, y1 - y0
        segment_length = math.hypot(dx, dy)
        if segment_length <= 1e-6:
            continue
        consumed = 0.0
        while consumed < segment_length - 1e-6:
            take = min(remaining, segment_length - consumed)
            t0 = consumed / segment_length
            t1 = (consumed + take) / segment_length
            ax, ay = x0 + dx * t0, y0 + dy * t0
            bx, by = x0 + dx * t1, y0 + dy * t1
            if on:
                if style == "dotted":
                    cx, cy = (ax + bx) / 2.0, (ay + by) / 2.0
                    radius = width / 2.0
                    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=fill)
                else:
                    draw.line((ax, ay, bx, by), fill=fill, width=width)
            consumed += take
            remaining -= take
            if remaining <= 1e-6:
                pattern_index = (pattern_index + 1) % len(dash)
                remaining = dash[pattern_index]
                on = pattern_index % 2 == 0


def _draw_procedural_base_border(local, preset, frame_scale):
    base = preset.get("base_border") if isinstance(preset.get("base_border"), dict) else {}
    if base.get("enabled") is False:
        return True
    layers = base.get("layers") if isinstance(base.get("layers"), list) else []
    if not layers:
        return False
    source_size = preset.get("source_size") if isinstance(preset.get("source_size"), dict) else {}
    native_short = max(1.0, min(float(source_size.get("width", 1024) or 1024), float(source_size.get("height", 1536) or 1536)))
    unit_scale = min(local.width, local.height) / native_short * frame_scale
    draw = ImageDraw.Draw(local)
    base_inset = float(base.get("inset", 0) or 0) * unit_scale
    base_radius = float(base.get("radius", 0) or 0) * unit_scale
    for layer in layers:
        line_width = max(1.0, float(layer.get("width", 1) or 1) * unit_scale)
        inset = base_inset + float(layer.get("offset", 0) or 0) * unit_scale + line_width / 2.0
        points = _rounded_rectangle_polyline(local.width, local.height, inset, base_radius)
        dash = [float(value) * unit_scale for value in (layer.get("dash") or [])]
        _draw_patterned_polyline(
            draw,
            points,
            _rgba(layer.get("color"), "#ffffff"),
            line_width,
            str(layer.get("style") or "solid"),
            dash,
        )
    return True


def _draw_decorated_border_frame(local, preset, frame_scale):
    if not _draw_procedural_base_border(local, preset, frame_scale):
        return False
    images = {}
    for key, asset_src in (preset.get("decorated_corners") or {}).items():
        if not asset_src:
            continue
        path = _frame_asset_path(asset_src)
        image = _load_cached_rgba(path) if path and os.path.exists(path) else None
        if image is None:
            return False
        images[key] = image
    for key, asset_src in (preset.get("decorated_items") or {}).items():
        path = _frame_asset_path(asset_src)
        image = _load_cached_rgba(path) if path and os.path.exists(path) else None
        if image is None:
            return False
        images[key] = image
    source_size = preset.get("source_size") if isinstance(preset.get("source_size"), dict) else {}
    native_short = max(1.0, min(float(source_size.get("width", 1024) or 1024), float(source_size.get("height", 1536) or 1536)))
    part_scale = min(local.width, local.height) / native_short * frame_scale
    part_sizes = {}
    for key, image in images.items():
        width, height = image.size
        target_width = float((preset.get("decorated_targets") or {}).get(key, 0) or 0)
        if target_width > 0:
            target_scale = target_width / max(1.0, float(max(width, height)))
            width *= target_scale
            height *= target_scale
        part_sizes[key] = (width, height)
    placements = _decorated_border_layout(
        local.width,
        local.height,
        part_sizes,
        preset.get("decorated_edges"),
        part_scale,
        preset.get("decorated_layout"),
        preset.get("decorated_fillers"),
    )
    for key, x, y, width, height in placements:
        image = images.get(key)
        if image is None:
            continue
        draw_size = (max(1, int(round(width))), max(1, int(round(height))))
        if image.size != draw_size:
            image = image.resize(draw_size, Image.Resampling.LANCZOS)
        _paste_clipped(local, image, int(round(x)), int(round(y)))
    return True

def _effect_rgba(value, default, opacity):
    red, green, blue, alpha = _rgba(value, default)
    alpha = int(round(alpha * max(0.0, min(1.0, float(opacity)))))
    return red, green, blue, max(0, min(255, alpha))


def _apply_frame_effects(local, element, scale):
    shadow_enabled = bool(element.get("shadow_enabled", False))
    glow_enabled = bool(element.get("glow_enabled", False))
    shadow_x = int(round(float(element.get("shadow_x", 0) or 0) * scale))
    shadow_y = int(round(float(element.get("shadow_y", 0) or 0) * scale))
    shadow_blur = max(0.0, float(element.get("shadow_blur", 0) or 0) * scale)
    glow_blur = max(0.0, float(element.get("glow_blur", 0) or 0) * scale)
    glow_spread = max(0.0, float(element.get("glow_spread", 0) or 0) * scale)
    shadow_extent = int(math.ceil(shadow_blur * 3.0 + max(abs(shadow_x), abs(shadow_y))))
    glow_extent = int(math.ceil(glow_blur * 3.0 + glow_spread))
    padding = max(0, shadow_extent if shadow_enabled else 0, glow_extent if glow_enabled else 0)
    if not padding and not shadow_enabled and not glow_enabled:
        result = local
    else:
        result = Image.new(
            "RGBA",
            (local.width + padding * 2, local.height + padding * 2),
            (0, 0, 0, 0),
        )
        source_alpha = local.getchannel("A")
        if glow_enabled:
            glow_mask = Image.new("L", result.size, 0)
            glow_mask.paste(source_alpha, (padding, padding))
            spread_radius = int(round(glow_spread))
            if spread_radius > 0:
                spread_radius = min(63, spread_radius)
                glow_mask = glow_mask.filter(ImageFilter.MaxFilter(spread_radius * 2 + 1))
            if glow_blur > 0:
                glow_mask = glow_mask.filter(ImageFilter.GaussianBlur(glow_blur))
            glow = Image.new(
                "RGBA",
                result.size,
                _effect_rgba(
                    element.get("glow_color"),
                    "#ffffff",
                    element.get("glow_opacity", 0.75),
                ),
            )
            glow_alpha = glow.getchannel("A")
            glow.putalpha(
                Image.eval(
                    glow_mask,
                    lambda value: int(value * glow_alpha.getextrema()[1] / 255),
                )
            )
            result.alpha_composite(glow)
        if shadow_enabled:
            shadow_mask = Image.new("L", result.size, 0)
            shadow_mask.paste(source_alpha, (padding + shadow_x, padding + shadow_y))
            if shadow_blur > 0:
                shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(shadow_blur))
            shadow = Image.new(
                "RGBA",
                result.size,
                _effect_rgba(
                    element.get("shadow_color"),
                    "#000000",
                    element.get("shadow_opacity", 0.55),
                ),
            )
            shadow_alpha_value = shadow.getchannel("A").getextrema()[1]
            shadow.putalpha(
                Image.eval(
                    shadow_mask,
                    lambda value: int(value * shadow_alpha_value / 255),
                )
            )
            result.alpha_composite(shadow)
        result.alpha_composite(local, (padding, padding))

    opacity = max(0.0, min(1.0, float(element.get("opacity", 1) or 0)))
    if opacity < 1:
        result.putalpha(result.getchannel("A").point(lambda value: int(value * opacity)))
    return result


def _draw_frame_asset(layer, element, scale, canvas_width, canvas_height):
    preset_id = str(element.get("frame_preset_id") or "")
    preset = _FRAME_PRESETS.get(preset_id, {})
    x, y, width, height, fit_to_canvas = _frame_bounds(element, canvas_width, canvas_height)
    box_w = max(1, int(round(width * scale)))
    box_h = max(1, int(round(height * scale)))
    mode = str(
        element.get("frame_mode")
        or preset.get("render_mode")
        or preset.get("frame_mode")
        or "nine-slice"
    )
    local = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))

    if mode in {"edge-repeat", "decorated-border"}:
        frame_scale = max(0.1, min(4.0, float(element.get("frame_scale", preset.get("default_scale", 100)) or 100) / 100.0))
        source_size = preset.get("source_size") if isinstance(preset.get("source_size"), dict) else {}
        native_short_side = max(
            1.0,
            min(float(source_size.get("width", 1024) or 1024), float(source_size.get("height", 1536) or 1536)),
        )
        source_scale = min(width, height) / native_short_side * frame_scale
        if source_scale > 1.25:
            warning_key = (preset_id, round(source_scale, 2))
            if warning_key not in _FRAME_SCALE_WARNED:
                _FRAME_SCALE_WARNED.add(warning_key)
                action = "replace or regenerate the frame master" if source_scale > 1.5 else "check decorative part sharpness"
                print(f"[Speech Bubble] Frame '{preset_id}' part/source scale is {source_scale:.2f}x; {action}.")
        drawn = (
            _draw_edge_repeat_frame(local, preset, frame_scale)
            if mode == "edge-repeat"
            else _draw_decorated_border_frame(local, preset, frame_scale)
        )
        if not drawn:
            return False
    else:
        frame_scale_value = max(10.0, min(400.0, float(element.get("frame_scale", 100) or 100)))
        use_2x = frame_scale_value > 100 or max(width * scale, height * scale) > 1536
        asset_path = (_FRAME_ASSETS_2X.get(preset_id) if use_2x else None) or _FRAME_ASSETS.get(preset_id)
        if not asset_path or not os.path.exists(asset_path):
            return False
        source = _load_cached_rgba(asset_path)
        if source is None:
            return False

    if mode == "full-overlay":
        fit_mode = str(element.get("fit_mode") or preset.get("fit_mode") or "cover").lower()
        if fit_mode not in {"cover", "contain", "stretch", "tile"}:
            fit_mode = "cover"
        frame_scale = max(0.1, min(4.0, float(element.get("frame_scale", 100) or 100) / 100.0))
        source_w, source_h = source.size
        if fit_mode == "stretch":
            draw_w = max(1, int(round(box_w * frame_scale)))
            draw_h = max(1, int(round(box_h * frame_scale)))
            fitted = source.resize((draw_w, draw_h), Image.Resampling.LANCZOS)
            local.alpha_composite(fitted, ((box_w - draw_w) // 2, (box_h - draw_h) // 2))
        elif fit_mode == "tile":
            tile_w = max(1, int(round(source_w * frame_scale * scale)))
            tile_h = max(1, int(round(source_h * frame_scale * scale)))
            tile = source.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            for tile_y in range(0, box_h, tile_h):
                for tile_x in range(0, box_w, tile_w):
                    local.alpha_composite(tile, (tile_x, tile_y))
        else:
            base_scale = (
                max(box_w / max(1, source_w), box_h / max(1, source_h))
                if fit_mode == "cover"
                else min(box_w / max(1, source_w), box_h / max(1, source_h))
            )
            draw_scale = max(0.001, base_scale * frame_scale)
            draw_w = max(1, int(round(source_w * draw_scale)))
            draw_h = max(1, int(round(source_h * draw_scale)))
            fitted = source.resize((draw_w, draw_h), Image.Resampling.LANCZOS)
            local.alpha_composite(fitted, ((box_w - draw_w) // 2, (box_h - draw_h) // 2))
    elif mode not in {"edge-repeat", "decorated-border"}:
        slice_data = element.get("frame_slice") or preset.get("slice") or preset.get("frame_slice")
        source_w, source_h = source.size
        source_left, source_top, source_right, source_bottom = _frame_slice_pixels(
            slice_data,
            source_w,
            source_h,
        )
        fit_scale = min(width / max(1, source_w), height / max(1, source_h))
        frame_scale = max(0.1, min(4.0, float(element.get("frame_scale", 100) or 100) / 100.0))
        source_scale = fit_scale * frame_scale
        if source_scale > 1.25:
            warning_key = (preset_id, round(source_scale, 2))
            if warning_key not in _FRAME_SCALE_WARNED:
                _FRAME_SCALE_WARNED.add(warning_key)
                action = "replace or regenerate the frame master" if source_scale > 1.5 else "check corner sharpness"
                print(
                    f"[Speech Bubble] Frame '{preset_id}' corner/source scale is {source_scale:.2f}x; {action}."
                )
        destination_scale = max(0.001, fit_scale * frame_scale * scale)
        left = max(1, int(round(source_left * destination_scale)))
        right = max(1, int(round(source_right * destination_scale)))
        top = max(1, int(round(source_top * destination_scale)))
        bottom = max(1, int(round(source_bottom * destination_scale)))
        if left + right > box_w:
            factor = box_w / max(1, left + right)
            left = max(1, int(round(left * factor)))
            right = max(1, box_w - left)
        if top + bottom > box_h:
            factor = box_h / max(1, top + bottom)
            top = max(1, int(round(top * factor)))
            bottom = max(1, box_h - top)
        middle_w = max(1, box_w - left - right)
        middle_h = max(1, box_h - top - bottom)

        def paste_part(source_box, destination_box):
            sx0, sy0, sx1, sy1 = source_box
            dx0, dy0, dx1, dy1 = destination_box
            if sx1 <= sx0 or sy1 <= sy0 or dx1 <= dx0 or dy1 <= dy0:
                return
            part = source.crop((sx0, sy0, sx1, sy1)).resize(
                (max(1, dx1 - dx0), max(1, dy1 - dy0)),
                Image.Resampling.LANCZOS,
            )
            local.alpha_composite(part, (dx0, dy0))

        paste_part((0, 0, source_left, source_top), (0, 0, left, top))
        paste_part(
            (source_left, 0, source_w - source_right, source_top),
            (left, 0, left + middle_w, top),
        )
        paste_part(
            (source_w - source_right, 0, source_w, source_top),
            (box_w - right, 0, box_w, top),
        )
        paste_part(
            (0, source_top, source_left, source_h - source_bottom),
            (0, top, left, top + middle_h),
        )
        paste_part(
            (source_w - source_right, source_top, source_w, source_h - source_bottom),
            (box_w - right, top, box_w, top + middle_h),
        )
        paste_part(
            (0, source_h - source_bottom, source_left, source_h),
            (0, box_h - bottom, left, box_h),
        )
        paste_part(
            (source_left, source_h - source_bottom, source_w - source_right, source_h),
            (left, box_h - bottom, left + middle_w, box_h),
        )
        paste_part(
            (source_w - source_right, source_h - source_bottom, source_w, source_h),
            (box_w - right, box_h - bottom, box_w, box_h),
        )

        if mode == "composite-frame":
            decorations = preset.get("attached_decorations") or []
            enabled = element.get("attached_decorations")
            enabled_ids = (
                {str(value) for value in enabled}
                if isinstance(enabled, list)
                else {str(decoration.get("id")) for decoration in decorations}
            )
            decoration_scale = max(
                0.001,
                min(box_w / max(1, source_w), box_h / max(1, source_h)) * frame_scale,
            )
            for decoration in decorations:
                decoration_id = str(decoration.get("id") or "")
                if not decoration_id or decoration_id not in enabled_ids:
                    continue
                decoration_src = (
                    decoration.get("asset_src_2x") if use_2x else None
                ) or decoration.get("asset_src")
                decoration_path = _frame_asset_path(decoration_src)
                if not decoration_path or not os.path.exists(decoration_path):
                    continue
                decoration_image = _load_cached_rgba(decoration_path)
                if decoration_image is None:
                    continue
                item_scale = max(0.01, float(decoration.get("scale", 1) or 1))
                draw_w = max(1, int(round(decoration_image.width * decoration_scale * item_scale)))
                draw_h = max(1, int(round(decoration_image.height * decoration_scale * item_scale)))
                if (draw_w, draw_h) != decoration_image.size:
                    decoration_image = decoration_image.resize(
                        (draw_w, draw_h),
                        Image.Resampling.LANCZOS,
                    )
                anchor_x = box_w * float(decoration.get("x_ratio", 0.5) or 0.5)
                anchor_y = box_h * (1.0 - float(decoration.get("bottom_ratio", 0) or 0))
                _paste_clipped(
                    local,
                    decoration_image,
                    int(round(anchor_x - draw_w / 2)),
                    int(round(anchor_y - draw_h)),
                )

    if element.get("flip_x"):
        local = local.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if element.get("flip_y"):
        local = local.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    local = _apply_frame_effects(local, element, scale)
    rotation = 0.0 if fit_to_canvas else float(element.get("rotation", 0) or 0)
    if rotation % 360:
        local = local.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)
    center_x = (x + width / 2) * scale
    center_y = (y + height / 2) * scale
    _paste_clipped(
        layer,
        local,
        int(round(center_x - local.width / 2)),
        int(round(center_y - local.height / 2)),
    )
    return True


def _draw_frame(layer, element, scale, canvas_width, canvas_height):
    if _draw_frame_asset(layer, element, scale, canvas_width, canvas_height):
        return
    x, y, width, height, fit_to_canvas = _frame_bounds(element, canvas_width, canvas_height)
    box_w = max(1, int(round(width * scale)))
    box_h = max(1, int(round(height * scale)))
    legacy_border_width = float(element.get("border_width", 36) or 0)
    border_width_x = max(
        0,
        int(round(float(element.get("border_width_x", legacy_border_width) or 0) * scale)),
    )
    border_width_y = max(
        0,
        int(round(float(element.get("border_width_y", legacy_border_width) or 0) * scale)),
    )
    border_width_x = min(border_width_x, box_w // 2)
    border_width_y = min(border_width_y, box_h // 2)
    inner_width = max(0, int(round(float(element.get("inner_stroke_width", 0) or 0) * scale)))
    corner_radius = max(0, int(round(float(element.get("corner_radius", 0) or 0) * scale)))
    corner_radius = min(corner_radius, box_w // 2, box_h // 2)

    local = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    border_mask = Image.new("L", local.size, 0)
    mask_draw = ImageDraw.Draw(border_mask)
    outer_box = (0, 0, box_w - 1, box_h - 1)
    mask_draw.rounded_rectangle(outer_box, radius=corner_radius, fill=255)
    inner_box = (
        border_width_x,
        border_width_y,
        box_w - 1 - border_width_x,
        box_h - 1 - border_width_y,
    )
    has_inner = inner_box[2] >= inner_box[0] and inner_box[3] >= inner_box[1]
    inner_radius = max(0, corner_radius - min(border_width_x, border_width_y))
    if has_inner:
        mask_draw.rounded_rectangle(inner_box, radius=inner_radius, fill=0)
    _composite_color_mask(local, border_mask, _rgba(element.get("border_color"), "#ffffff"))

    if inner_width and has_inner:
        outline_mask = Image.new("L", local.size, 0)
        outline_draw = ImageDraw.Draw(outline_mask)
        outline_draw.rounded_rectangle(
            inner_box,
            radius=inner_radius,
            outline=255,
            width=min(inner_width, max(1, min(box_w, box_h) // 2)),
        )
        _composite_color_mask(
            local,
            outline_mask,
            _rgba(element.get("inner_stroke_color"), "#111111"),
        )

    if element.get("flip_x"):
        local = local.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if element.get("flip_y"):
        local = local.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    local = _apply_frame_effects(local, element, scale)
    rotation = 0.0 if fit_to_canvas else float(element.get("rotation", 0) or 0)
    if rotation % 360:
        local = local.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)

    center_x = (x + width / 2) * scale
    center_y = (y + height / 2) * scale
    _paste_clipped(
        layer,
        local,
        int(round(center_x - local.width / 2)),
        int(round(center_y - local.height / 2)),
    )

_EMPHASIS_EDGE_OVERSHOOT = 0.035

_EMPHASIS_PRESETS = {
    "center": {
        "line_count": 180, "inner_x": 0.15, "inner_y": 0.20,
        "line_width": 0.006, "line_length": 1.0, "taper": 1.0,
        "center_x": 0.5, "center_y": 0.5,
        "length_random": 0.0, "inner_random": 0.5,
        "width_random": 0.48, "spacing_random": 0.38,
    },
    "wide": {
        "line_count": 210, "inner_x": 0.27, "inner_y": 0.16,
        "line_width": 0.005, "line_length": 1.0, "taper": 1.0,
        "center_x": 0.5, "center_y": 0.5,
        "length_random": 0.0, "inner_random": 0.5,
        "width_random": 0.55, "spacing_random": 0.42,
    },
    "tall": {
        "line_count": 190, "inner_x": 0.13, "inner_y": 0.29,
        "line_width": 0.0055, "line_length": 1.0, "taper": 1.0,
        "center_x": 0.5, "center_y": 0.5,
        "length_random": 0.0, "inner_random": 0.5,
        "width_random": 0.50, "spacing_random": 0.42,
    },
    "side": {
        "line_count": 130, "inner_x": 0.15, "inner_y": 0.20,
        "line_width": 0.008, "line_length": 1.0, "taper": 1.0,
        "center_x": -0.12, "center_y": 0.5,
        "length_random": 0.0, "inner_random": 0.5,
        "width_random": 0.50, "spacing_random": 0.34,
    },
}


def _emphasis_clamp(value, minimum, maximum, fallback):
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = fallback
    if not math.isfinite(number):
        number = fallback
    return max(minimum, min(maximum, number))


class _EmphasisMulberry32:
    def __init__(self, seed):
        self.value = int(seed) & 0xFFFFFFFF

    def random(self):
        self.value = (self.value + 0x6D2B79F5) & 0xFFFFFFFF
        value = self.value
        result = ((value ^ (value >> 15)) * (1 | value)) & 0xFFFFFFFF
        mixed = (
            result
            + (((result ^ (result >> 7)) * (61 | result)) & 0xFFFFFFFF)
        ) & 0xFFFFFFFF
        result = (result ^ mixed) & 0xFFFFFFFF
        result ^= result >> 14
        return (result & 0xFFFFFFFF) / 4294967296.0


def _normalize_emphasis_params(source):
    preset_id = source.get("preset", "center")
    if preset_id not in _EMPHASIS_PRESETS:
        preset_id = "center"
    base = _EMPHASIS_PRESETS[preset_id]
    try:
        seed = int(float(source.get("seed", 0) or 0)) & 0xFFFFFFFF
    except (TypeError, ValueError, OverflowError):
        seed = 0
    return {
        "preset": preset_id,
        "line_count": round(_emphasis_clamp(
            source.get("line_count"), 20, 500, base["line_count"]
        )),
        "inner_x": _emphasis_clamp(
            source.get("inner_x"), 0.03, 0.65, base["inner_x"]
        ),
        "inner_y": _emphasis_clamp(
            source.get("inner_y"), 0.03, 0.65, base["inner_y"]
        ),
        "line_width": _emphasis_clamp(
            source.get("line_width"), 0.0005, 0.035, base["line_width"]
        ),
        "line_length": _emphasis_clamp(
            source.get("line_length"), 0.15, 1.0, base["line_length"]
        ),
        "taper": _emphasis_clamp(
            source.get("taper"), 0.0, 1.0, base["taper"]
        ),
        "overshoot": _EMPHASIS_EDGE_OVERSHOOT,
        "center_x": _emphasis_clamp(
            source.get("center_x"), -0.5, 1.5, base["center_x"]
        ),
        "center_y": _emphasis_clamp(
            source.get("center_y"), -0.5, 1.5, base["center_y"]
        ),
        "length_random": _emphasis_clamp(
            source.get("length_random"), 0.0, 1.0, base["length_random"]
        ),
        "inner_random": _emphasis_clamp(
            source.get("inner_random"), 0.0, 1.0, base["inner_random"]
        ),
        "width_random": _emphasis_clamp(
            source.get("width_random"), 0.0, 1.0, base["width_random"]
        ),
        "spacing_random": _emphasis_clamp(
            source.get("spacing_random"), 0.0, 1.0, base["spacing_random"]
        ),
        "seed": seed,
    }


def _emphasis_ellipse_radius(radius_x, radius_y, angle):
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return 1.0 / math.sqrt(
        cosine * cosine / (radius_x * radius_x)
        + sine * sine / (radius_y * radius_y)
    )


def _emphasis_ray_box_interval(
    origin_x, origin_y, direction_x, direction_y, width, height
):
    enter = -math.inf
    exit_ = math.inf
    for origin, direction, minimum, maximum in (
        (origin_x, direction_x, 0.0, width),
        (origin_y, direction_y, 0.0, height),
    ):
        if abs(direction) < 1e-12:
            if origin < minimum or origin > maximum:
                return None
            continue
        near = (minimum - origin) / direction
        far = (maximum - origin) / direction
        if near > far:
            near, far = far, near
        enter = max(enter, near)
        exit_ = min(exit_, far)
        if enter > exit_:
            return None
    if not math.isfinite(exit_) or exit_ <= 0:
        return None
    return max(0.0, enter), exit_


def _generate_emphasis_rays(source, width, height):
    params = _normalize_emphasis_params(source)
    width = max(1.0, float(width))
    height = max(1.0, float(height))
    random = _EmphasisMulberry32(params["seed"])
    center_x = params["center_x"] * width
    center_y = params["center_y"] * height
    base_size = min(width, height)
    radius_x = max(2.0, params["inner_x"] * width)
    radius_y = max(2.0, params["inner_y"] * height)
    overshoot = base_size * params["overshoot"]
    rays = []
    for index in range(params["line_count"]):
        regular = index / params["line_count"] * math.tau
        jitter = (
            (random.random() - 0.5)
            * (math.tau / params["line_count"])
            * params["spacing_random"]
            * 1.9
        )
        angle = regular + jitter
        direction_x = math.cos(angle)
        direction_y = math.sin(angle)
        interval = _emphasis_ray_box_interval(
            center_x, center_y, direction_x, direction_y, width, height
        )
        if interval is None:
            continue
        entry, exit_ = interval
        inner = _emphasis_ellipse_radius(radius_x, radius_y, angle)
        inner_random_sample = random.random()
        length_random_sample = random.random()
        width_random_sample = random.random()
        inner_jitter = (
            inner
            * params["inner_random"]
            * (inner_random_sample - 0.5)
            * 0.8
        )
        minimum_start = entry - overshoot
        nominal_start = max(minimum_start, inner)
        start_base = max(minimum_start, inner + inner_jitter)
        outer = exit_ + overshoot
        nominal_usable = max(0.0, outer - nominal_start)
        if nominal_usable <= 1e-6:
            continue
        start = max(0.0, start_base)
        length_factor = 1.0 - params["length_random"] * length_random_sample
        end = outer - nominal_usable * (
            1.0 - params["line_length"] * length_factor
        )
        if end <= start + 1e-6:
            continue
        width_factor = (
            1.0
            + (width_random_sample - 0.5)
            * 2.0
            * params["width_random"]
        )
        outer_width = max(
            0.3, base_size * params["line_width"] * width_factor
        )
        inner_width = max(0.05, outer_width * (1.0 - params["taper"]))
        perpendicular_x = -direction_y
        perpendicular_y = direction_x
        start_x = center_x + direction_x * start
        start_y = center_y + direction_y * start
        end_x = center_x + direction_x * end
        end_y = center_y + direction_y * end
        rays.append([
            [
                (start_x + perpendicular_x * inner_width / 2.0) / width,
                (start_y + perpendicular_y * inner_width / 2.0) / height,
            ],
            [
                (end_x + perpendicular_x * outer_width / 2.0) / width,
                (end_y + perpendicular_y * outer_width / 2.0) / height,
            ],
            [
                (end_x - perpendicular_x * outer_width / 2.0) / width,
                (end_y - perpendicular_y * outer_width / 2.0) / height,
            ],
            [
                (start_x - perpendicular_x * inner_width / 2.0) / width,
                (start_y - perpendicular_y * inner_width / 2.0) / height,
            ],
        ])
    return rays


def _validated_emphasis_rays(value):
    if not isinstance(value, list) or not value or len(value) > 500:
        return None
    output = []
    for polygon in value:
        if not isinstance(polygon, list) or len(polygon) != 4:
            return None
        clean_polygon = []
        for point in polygon:
            if not isinstance(point, list) or len(point) != 2:
                return None
            try:
                x = float(point[0])
                y = float(point[1])
            except (TypeError, ValueError):
                return None
            if (
                not math.isfinite(x)
                or not math.isfinite(y)
                or abs(x) > 4
                or abs(y) > 4
            ):
                return None
            clean_polygon.append([x, y])
        output.append(clean_polygon)
    return output


def _draw_emphasis_lines(layer, element, scale):
    x = _emphasis_clamp(element.get("x"), -8192, 8192, 0)
    y = _emphasis_clamp(element.get("y"), -8192, 8192, 0)
    width = _emphasis_clamp(
        element.get("w"), 1, 8192, layer.width / scale
    )
    height = _emphasis_clamp(
        element.get("h"), 1, 8192, layer.height / scale
    )
    rays = _validated_emphasis_rays(element.get("rays"))
    if rays is None:
        rays = _generate_emphasis_rays(element, width, height)
    red, green, blue, color_alpha = _rgba(
        element.get("color"), "#000000"
    )
    alpha = round(
        color_alpha
        * _emphasis_clamp(element.get("opacity"), 0.0, 1.0, 1.0)
    )
    local_width = max(1, round(width * scale))
    local_height = max(1, round(height * scale))
    local = Image.new(
        "RGBA", (local_width, local_height), (0, 0, 0, 0)
    )
    draw = ImageDraw.Draw(local)
    for polygon in rays:
        draw.polygon(
            [
                (
                    point[0] * local_width,
                    point[1] * local_height,
                )
                for point in polygon
            ],
            fill=(red, green, blue, alpha),
        )
    if element.get("flip_x"):
        local = local.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if element.get("flip_y"):
        local = local.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    rotation = _emphasis_clamp(
        element.get("rotation"), -180, 180, 0
    )
    if rotation % 360:
        local = local.rotate(
            -rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
    center_x = (x + width / 2.0) * scale
    center_y = (y + height / 2.0) * scale
    _paste_clipped(
        layer,
        local,
        round(center_x - local.width / 2.0),
        round(center_y - local.height / 2.0),
    )


def _render_layer(width, height, layout, font_path, supersample):
    scale = max(1, int(supersample))
    layer = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    raw_elements = [element for element in layout.get("elements", []) if isinstance(element, dict)]
    normal_elements = [
        element
        for element in raw_elements
        if not (element.get("type") == "frame" and element.get("pin_to_top", True))
    ]
    pinned_frames = [
        element
        for element in raw_elements
        if element.get("type") == "frame" and element.get("pin_to_top", True)
    ]
    # The merge masks are measured in document pixels, like the Canvas does, so the
    # 256 px body mask budget does not shrink with the render supersample.
    merge_groups = _bubble_merge_groups(raw_elements, _bubble_merge_mode(layout))
    for element in [*normal_elements, *pinned_frames]:
        if element.get("visible") is False:
            continue
        if element.get("type") == "frame":
            _draw_frame(layer, element, scale, width, height)
        elif element.get("type") == "emphasis_lines":
            _draw_emphasis_lines(layer, element, scale)
        elif element.get("type") in ("bubble", "shape"):
            bubble_layer = Image.new("RGBA", layer.size, (0, 0, 0, 0))
            group = merge_groups.get(id(element))
            if group is not None:
                _draw_bubble_group_member(bubble_layer, element, group, scale)
                layer.alpha_composite(bubble_layer)
                continue
            _draw_bubble(bubble_layer, element, scale)
            _apply_element_opacity(bubble_layer, element)
            rotation = float(element.get("rotation", 0) or 0)
            if rotation % 360:
                center = (
                    (float(element.get("x", 0)) + float(element.get("w", 1)) / 2) * scale,
                    (float(element.get("y", 0)) + float(element.get("h", 1)) / 2) * scale,
                )
                bubble_layer = bubble_layer.rotate(
                    -rotation,
                    resample=Image.Resampling.BICUBIC,
                    center=center,
                    expand=False,
                )
            layer.alpha_composite(bubble_layer)
        elif element.get("type") == "text":
            _draw_text_layer(layer, element, font_path, scale)
        elif element.get("type") in ("sfx", "sfx_stamp"):
            _draw_sfx_stamp(layer, element, scale)
    if scale > 1:
        layer = layer.resize((width, height), Image.Resampling.LANCZOS)
    return layer


def parse_layout(raw):
    """Parse a layout JSON string/dict using the original renderer contract."""
    return _parse_layout(raw)


def render_overlay(width, height, layout_json, font_path="", supersample=2):
    """Render only the transparent speech-bubble overlay."""
    width = max(1, int(width))
    height = max(1, int(height))
    supersample = max(1, min(4, int(supersample or 2)))
    layout = _parse_layout(layout_json)
    return _render_layer(width, height, layout, font_path or "", supersample), layout


def render_composite(background, layout_json, font_path="", supersample=2):
    """Render overlay and composite it over a PIL background image."""
    background = background.convert("RGBA")
    overlay, layout = render_overlay(
        background.width,
        background.height,
        layout_json,
        font_path=font_path,
        supersample=supersample,
    )
    if layout.get("background_visible", True):
        composite = Image.alpha_composite(background, overlay)
    else:
        composite = overlay.copy()
    return composite, overlay, layout


def clear_render_caches():
    _font_path_from_id.cache_clear()
    _load_dialogue_asset.cache_clear()


def rebuild_asset_caches():
    """Compatibility entry point for callers of the original renderer API."""
    counts = asset_catalog.rebuild_asset_caches()
    clear_render_caches()
    return counts


__all__ = [
    "DEFAULT_LAYOUT",
    "get_frame_asset_catalog",
    "get_sfx_asset_catalog",
    "reload_sfx_asset_catalog",
    "rebuild_asset_caches",
    "parse_layout",
    "render_overlay",
    "render_composite",
]
