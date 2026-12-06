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


def _classify(pixel):
    red, green, blue, alpha = pixel
    if alpha < 40:
        return "."
    if red < 80 and green < 80 and blue < 80:
        return "D"
    if red > 200 and green > 200 and blue > 200:
        return "L"
    return "?"


def _scan_runs(image, y, x0, x1):
    """Classify a horizontal pixel run and return the colour runs in it."""
    runs = []
    for x in range(x0, x1):
        kind = _classify(image.getpixel((x, y)))
        if kind in ".?":
            continue
        if runs and runs[-1] == kind:
            continue
        runs.append(kind)
    return runs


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
    original = renderer._bubble_body_mask

    def spy(geometry, ratio):
        mask = original(geometry, ratio)
        calls.append((ratio, mask))
        return mask

    monkeypatch.setattr(renderer, "_bubble_body_mask", spy)
    bubbles = [_bubble(100, 100, True), _bubble(300, 140, True)]
    layout = {"version": 1, "elements": bubbles}
    renderer.render_overlay(800, 500, json.dumps(layout), supersample=1)
    renderer.render_overlay(800, 500, json.dumps(layout), supersample=2)
    assert len(calls) == 4
    assert calls[:2] == calls[2:]
    for ratio, (top, bottom, _rows, _area) in calls:
        assert abs(ratio - renderer.MAX_BODY_MASK_SIDE / 384.0) < 1e-9
        assert 0 < bottom - top <= renderer.MAX_BODY_MASK_SIDE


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


def test_chain_of_three_merges_into_one_group():
    first = _bubble(60, 60, True, w=300, h=200, fill="#ff0000")
    second = _bubble(250, 100, True, w=300, h=200, fill="#00ff00")
    third = _bubble(440, 140, True, w=300, h=200, fill="#00ffff")
    groups = renderer._bubble_merge_groups([first, second, third], "single")
    # One group of three members, the lowest member of the stack is the parent.
    assert len(groups) == 3
    for element in (first, second, third):
        entry = groups[id(element)]
        assert len(entry["members"]) == 3
        assert entry["parent"] is first
    overlay = _render([first, second, third])
    # No inner frame at either junction of the chain.
    assert _dark_pixels(overlay, (244, 186, 249, 214)) == 0
    assert _dark_pixels(overlay, (434, 226, 439, 254)) == 0
    # The outer contour of the merged figure stays.
    assert _dark_pixels(overlay, (54, 146, 59, 174)) > 0
    # The style comes from the parent, the colours of the other members are not drawn.
    assert _count_pixels(overlay, lambda r, g, b: g > 180 and r < 90 and b < 90) == 0
    assert _count_pixels(overlay, lambda r, g, b: b > 180 and r < 90 and g < 90) == 0
    assert _count_pixels(overlay, lambda r, g, b: r > 180 and g < 90 and b < 90) > 0
    # Without the flag the same chain keeps the inner frames, so the probes above bite.
    unmerged = _render(
        [
            _bubble(60, 60, False, w=300, h=200),
            _bubble(250, 100, False, w=300, h=200),
            _bubble(440, 140, False, w=300, h=200),
        ]
    )
    assert _dark_pixels(unmerged, (244, 186, 249, 214)) > 0
    assert _dark_pixels(unmerged, (434, 226, 439, 254)) > 0


def test_double_stroke_keeps_three_band_union_outline():
    parent = _bubble(100, 100, True, stroke_style="double")
    child = _bubble(300, 140, True, stroke_style="double")
    overlay = _render([parent, child])
    # Outside the union boundary the outline keeps the dark / light / dark bands.
    for row in range(216, 230):
        assert _scan_runs(overlay, row, 85, 100) == ["D", "L", "D"]
    # The inner frame of the second bubble is not drawn.
    assert _dark_pixels(overlay, (285, 248, 290, 277)) == 0


def test_tails_and_thought_dots_join_the_union_mask():
    parent = _bubble(100, 100, True, fill="#ff0000")
    child = _bubble(300, 140, True, fill="#00ff00", tail="bottom-right")
    overlay = _render([parent, child])
    tip_x = int(300 + 0.95 * 380)
    tip_y = int(140 + 1.18 * 245)
    # A point on the tail axis, close to the tip but covered by the fill.
    axis_x = int(300 + 0.95 * 380 * 0.8 + 380 / 2 * 0.2)
    axis_y = int(140 + 1.18 * 245 * 0.8 + 245 / 2 * 0.2)
    # The tail belongs to the merged figure and is filled with the parent colour.
    assert overlay.getpixel((axis_x, axis_y)) == (255, 0, 0, 255)
    # The union outline wraps around the tail tip.
    assert _dark_pixels(overlay, (tip_x - 12, tip_y - 8, tip_x + 6, tip_y + 6)) > 0
    # The colour of the child is never drawn.
    assert _count_pixels(overlay, lambda r, g, b: g > 180 and r < 90 and b < 90) == 0
    # The thought dots belong to the union mask and take the parent colour.
    dotted = _bubble(300, 140, True, fill="#00ff00", tail="bottom-right", tail_style="dots")
    overlay = _render([parent, dotted])
    for center_x, center_y, _radius in renderer._thought_tail_circles(dotted, 1):
        assert overlay.getpixel((int(center_x), int(center_y))) == (255, 0, 0, 255)


def test_tails_do_not_take_part_in_the_overlap_test():
    parent = _bubble(100, 100, True, fill="#ff0000")
    # The body of the child is far away, but its long tail reaches into the parent body.
    child = _bubble(560, 300, True, fill="#00ff00", tail="left", tail_tip_x=-0.5526, tail_tip_y=0.0)
    assert renderer._bubble_merge_groups([parent, child], "single") == {}
    overlay = _render([parent, child])
    # The tail crosses the body of the parent...
    assert overlay.getpixel((350, 300))[:3] == (0, 255, 0)
    # ...but the bodies do not intersect, so the child keeps its own outline.
    assert _dark_pixels(overlay, (743, 293, 757, 300)) > 0


def test_merged_group_has_uniform_parent_opacity():
    parent = _bubble(100, 100, True, opacity=0.5)
    child = _bubble(300, 140, True, opacity=1)
    overlay = _render([parent, child])
    parent_only = overlay.getpixel((200, 200))
    child_only = overlay.getpixel((560, 300))
    overlap = overlay.getpixel((400, 250))
    assert parent_only == child_only == overlap == (255, 255, 255, 127)


def test_touching_bodies_do_not_merge_but_overlapping_bodies_do():
    square = [{"x": x, "y": y} for x, y in [(0,0),(1,0),(1,1),(0,1)]]
    parent = _bubble(30, 30, True, w=100, h=100, path_points=square)
    for distance, grouped in [(99, True), (100, False), (100.5, False), (101, False)]:
        child = _bubble(30+distance, 30, True, w=100, h=100, path_points=square)
        assert bool(renderer._bubble_merge_groups([parent, child], "single")) is grouped


def test_half_opacity_group_keeps_an_intervening_layer_at_its_depth():
    square = [{"x": x, "y": y} for x, y in [(0,0),(1,0),(1,1),(0,1)]]
    parent = _bubble(30, 30, True, w=100, h=100, path_points=square, fill="#ff0000", opacity=.5, stroke_width=0)
    child = _bubble(80, 30, True, w=100, h=100, path_points=square, stroke_width=0)
    middle = _bubble(45, 55, False, w=120, h=50, path_points=square, fill="#0000ff", stroke_width=0)
    overlay = _render([parent, middle, child])
    assert overlay.getpixel((60,80)) == (0,0,255,255)
    assert overlay.getpixel((105,80)) == (127,0,128,255)
    assert overlay.getpixel((105,45)) == (255,0,0,127)


def test_enabling_large_bubble_in_another_panel_keeps_a_thin_merge():
    square = [{"x": x, "y": y} for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)]]
    left = _bubble(31, 30, True, w=100, h=100, path_points=square, fill="#ff0000",
                   general_comic_scope="panel", general_comic_panel_id="panel-a")
    right = _bubble(130, 30, True, w=100, h=100, path_points=square, fill="#0000ff",
                    general_comic_scope="panel", general_comic_panel_id="panel-a")
    large = _bubble(300, 30, False, w=1200, h=300, path_points=square,
                    general_comic_scope="panel", general_comic_panel_id="panel-b")
    elements = [left, right, large]

    def right_fill():
        overlay = _render(elements, "comic_layout")
        return overlay.getpixel((180, 80))

    assert right_fill() == (255, 0, 0, 255)
    large["merge_overlap"] = True
    assert right_fill() == (255, 0, 0, 255)
