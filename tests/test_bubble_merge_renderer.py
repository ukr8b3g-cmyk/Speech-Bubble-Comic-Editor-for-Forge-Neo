import json
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = spec_from_file_location(
    "speech_bubble_renderer",
    ROOT / "speech_bubble_forge" / "renderer.py",
)
renderer = module_from_spec(SPEC)
SPEC.loader.exec_module(renderer)

# Left edge of the second bubble (x=300, mid height y≈262), fully inside the first bubble.
INNER_BOX = (294, 248, 299, 277)
# Left border band of a dialogue panel placed at x=300 (outer + border stripes).
DIALOGUE_BORDER_BOX = (300, 248, 309, 277)
# The second oval ends at x=680 at mid height, so the dilated union stroke of the
# merged figure covers x=680..685 there.
UNION_OUTLINE_BOX = (676, 250, 684, 275)
# With the stroke removed, only the union shadow (offset by 6 px) can darken the
# band right outside the merged figure.
UNION_SHADOW_BOX = (680, 250, 690, 280)


def _bubble(x, y, merge_overlap, **extra):
    element = {
        "type": "bubble",
        "shape": "oval",
        "x": x,
        "y": y,
        "w": 380,
        "h": 245,
        "fill": "#ffffff",
        "stroke": "#111111",
        "stroke_width": 5,
        "tail": "none",
        "tail_style": "pointed",
        "stroke_style": "solid",
        "merge_overlap": merge_overlap,
        "visible": True,
        "opacity": 1,
    }
    element.update(extra)
    return element


def _dark_pixels(image, box):
    crop = image.crop(box).convert("RGBA")
    data = crop.tobytes()
    count = 0
    for offset in range(0, len(data), 4):
        r, g, b, a = data[offset:offset + 4]
        if a >= 200 and r < 80 and g < 80 and b < 80:
            count += 1
    return count


def _count_pixels(image, predicate):
    data = image.convert("RGBA").tobytes()
    count = 0
    for offset in range(0, len(data), 4):
        red, green, blue, alpha = data[offset:offset + 4]
        if alpha >= 200 and predicate(red, green, blue):
            count += 1
    return count


def _render(elements, active_workspace=None):
    layout = {"version": 1, "elements": elements}
    if active_workspace is not None:
        layout["active_workspace"] = active_workspace
    overlay, _layout = renderer.render_overlay(800, 500, json.dumps(layout), supersample=1)
    return overlay


def test_flagged_overlapping_bubbles_have_no_inner_border():
    overlay = _render([_bubble(100, 100, True), _bubble(300, 140, True)])
    assert _dark_pixels(overlay, INNER_BOX) == 0


def test_unflagged_overlapping_bubbles_keep_inner_border():
    overlay = _render([_bubble(100, 100, False), _bubble(300, 140, False)])
    assert _dark_pixels(overlay, INNER_BOX) > 0


def test_flagged_bubbles_in_same_comic_panel_merge():
    overlay = _render(
        [
            _bubble(100, 100, True, comic_scope="panel", comic_panel_id="p1"),
            _bubble(300, 140, True, comic_scope="panel", comic_panel_id="p1"),
        ],
        active_workspace="comic",
    )
    assert _dark_pixels(overlay, INNER_BOX) == 0


def test_flagged_bubbles_in_different_comic_panels_keep_inner_border():
    overlay = _render(
        [
            _bubble(100, 100, True, comic_scope="panel", comic_panel_id="p1"),
            _bubble(300, 140, True, comic_scope="panel", comic_panel_id="p2"),
        ],
        active_workspace="comic",
    )
    assert _dark_pixels(overlay, INNER_BOX) > 0


def test_flagged_bubbles_in_different_comic_stacks_keep_inner_border():
    overlay = _render(
        [
            _bubble(100, 100, True, comic_scope="panel", comic_panel_id="p1", comic_stack="below_image"),
            _bubble(300, 140, True, comic_scope="panel", comic_panel_id="p1", comic_stack="above_image"),
        ],
        active_workspace="comic",
    )
    assert _dark_pixels(overlay, INNER_BOX) > 0


def test_flagged_bubbles_in_same_general_panel_merge():
    overlay = _render(
        [
            _bubble(100, 100, True, general_comic_scope="panel", general_comic_panel_id="g1"),
            _bubble(300, 140, True, general_comic_scope="panel", general_comic_panel_id="g1"),
        ],
        active_workspace="comic_layout",
    )
    assert _dark_pixels(overlay, INNER_BOX) == 0


def test_flagged_bubbles_in_different_general_panels_keep_inner_border():
    overlay = _render(
        [
            _bubble(100, 100, True, general_comic_scope="panel", general_comic_panel_id="g1"),
            _bubble(300, 140, True, general_comic_scope="panel", general_comic_panel_id="g2"),
        ],
        active_workspace="comic_layout",
    )
    assert _dark_pixels(overlay, INNER_BOX) > 0


def test_missing_active_workspace_treats_all_bubbles_as_one_panel():
    overlay = _render(
        [
            _bubble(100, 100, True, comic_scope="panel", comic_panel_id="p1"),
            _bubble(300, 140, True, comic_scope="panel", comic_panel_id="p2"),
        ]
    )
    assert _dark_pixels(overlay, INNER_BOX) == 0


def test_dialogue_panels_are_excluded_from_merge():
    # shape == "dialogue": the panel keeps its own outer/border stripes.
    overlay = _render([_bubble(100, 100, True), _bubble(300, 140, True, shape="dialogue")])
    assert _dark_pixels(overlay, DIALOGUE_BORDER_BOX) > 0
    # A non-empty dialogue_style is a dialogue panel too.
    overlay = _render([_bubble(100, 100, True), _bubble(300, 140, True, dialogue_style="rpg")])
    assert _dark_pixels(overlay, DIALOGUE_BORDER_BOX) > 0


def test_non_parent_member_uses_parent_fill_and_opacity():
    parent = _bubble(100, 100, True, fill="#ff0000", stroke="#111111", opacity=1)
    child = _bubble(300, 140, True, fill="#0000ff", stroke="#ff00ff", opacity=0.5)
    overlay = _render([parent, child])
    # A pixel covered only by the child: parent fill colour, parent opacity.
    red, green, blue, alpha = overlay.getpixel((600, 200))
    assert alpha == 255
    assert red > 200 and green < 60 and blue < 60
    # The child stroke and fill colours are never drawn.
    assert _count_pixels(overlay, lambda r, g, b: r > 180 and b > 180 and g < 90) == 0
    assert _count_pixels(overlay, lambda r, g, b: b > 180 and r < 60 and g < 60) == 0


def test_merge_mask_is_measured_in_document_pixels(monkeypatch):
    calls = []
    original = renderer._bubble_body_mask_small

    def spy(element, scale, bounds, ratio):
        mask = original(element, scale, bounds, ratio)
        calls.append((element, scale, bounds, ratio, mask))
        return mask

    monkeypatch.setattr(renderer, "_bubble_body_mask_small", spy)
    bubbles = [_bubble(100, 100, True), _bubble(300, 140, True)]
    layout = {"version": 1, "elements": bubbles}
    renderer.render_overlay(800, 500, json.dumps(layout), supersample=2)
    assert calls
    for element, scale, bounds, ratio, mask in list(calls):
        # The body mask budget is spent in document pixels, like the Canvas does, so
        # the export arbitrates the overlap threshold on the same grid.
        assert scale == 1
        assert bounds == renderer._bubble_body_bounds(element, 1)
        assert abs(ratio - renderer.MAX_BODY_MASK_SIDE / 384.0) < 1e-9
        assert max(mask["image"].size) == renderer.MAX_BODY_MASK_SIDE


def test_merged_figure_keeps_outer_outline():
    parent = _bubble(100, 100, True)
    child = _bubble(300, 140, True)
    overlay = _render([parent, child])
    # The merged figure keeps a single outer contour...
    assert _dark_pixels(overlay, UNION_OUTLINE_BOX) > 0
    # ...and no inner frame.
    assert _dark_pixels(overlay, INNER_BOX) == 0


def test_merged_figure_keeps_union_shadow():
    parent = _bubble(
        100,
        100,
        True,
        stroke_width=0,
        shadow_enabled=True,
        shadow_color="#000000",
        shadow_x=6,
        shadow_y=6,
        shadow_blur=0,
    )
    child = _bubble(300, 140, True, shadow_enabled=False)
    overlay = _render([parent, child])
    # Without a stroke the only dark pixels outside the figure come from the shadow
    # of the union mask.
    assert _dark_pixels(overlay, UNION_SHADOW_BOX) > 0


def test_rotation_is_applied_before_merge_decision():
    # The rotated body of the child overlaps the parent body, the unrotated box does not.
    parent = _bubble(100, 100, True, shape="rounded_rect", w=200, h=200)
    child = _bubble(400, 0, True, shape="rounded_rect", w=40, h=400, rotation=90, stroke="#ff00ff")
    overlay = _render([parent, child])
    # The child outline is not drawn: the pair merged into one figure.
    assert _count_pixels(overlay, lambda r, g, b: r > 180 and b > 180 and g < 90) == 0
    # No inner frame where the child outline would have been.
    assert _dark_pixels(overlay, (215, 185, 220, 215)) == 0
    # The rotated child body is painted with the parent fill.
    assert overlay.getpixel((500, 200))[3] == 255

    # Only the unrotated boxes overlap: the rotated bodies do not, so no merge.
    parent = _bubble(100, 100, True, shape="rounded_rect", w=200, h=200)
    child = _bubble(200, 260, True, shape="rounded_rect", w=300, h=60, rotation=90, stroke="#ff00ff")
    overlay = _render([parent, child])
    # The child keeps its own outline around the rotated body.
    assert _count_pixels(overlay, lambda r, g, b: r > 180 and b > 180 and g < 90) > 0
