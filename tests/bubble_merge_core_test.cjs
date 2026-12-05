const assert = require("node:assert/strict");
const core = require("../web/project/bubble-merge-core.js");

const bubble = (id, extra = {}) => ({ id, type: "bubble", ...extra });

// 1. Пересекающаяся пара сливается, одиночный бабл — нет.
{
    const items = [bubble("a"), bubble("b"), bubble("c")];
    const groups = core.computeBubbleMergeGroups(items, {
        panelKey: () => "single",
        overlaps: (a, b) => (a.id === "a" && b.id === "b") || (a.id === "b" && b.id === "a"),
    });
    assert.equal(groups.size, 2);
    assert.equal(groups.get("a").isFirst, true);
    assert.equal(groups.get("a").parentId, "a");
    assert.equal(groups.get("b").isFirst, false);
    assert.equal(groups.get("b").parentId, "a");
    assert.equal(groups.get("b").groupId, "merge:a");
    assert.equal(groups.has("c"), false);
}

// 2. Цепочка x-b, a-b, b-c даёт одну группу; родитель — самый нижний в стопке.
{
    const items = [bubble("x"), bubble("a"), bubble("b"), bubble("c")];
    const pairs = new Set(["a|b", "b|c", "x|b"]);
    const groups = core.computeBubbleMergeGroups(items, {
        panelKey: () => "single",
        overlaps: (a, b) => pairs.has(`${a.id}|${b.id}`) || pairs.has(`${b.id}|${a.id}`),
    });
    assert.equal(groups.size, 4);
    assert.equal(groups.get("x").parentId, "x");
    assert.equal(groups.get("x").isFirst, true);
    assert.equal(groups.get("a").parentId, "x");
    assert.equal(groups.get("c").parentId, "x");
    assert.deepEqual(groups.get("x").members.map(item => item.id), ["x", "a", "b", "c"]);
}

// 3. Разные панели не сливаются, даже если тела пересекаются.
{
    const items = [
        bubble("a", { comic_scope: "panel", comic_panel_id: "p1" }),
        bubble("b", { comic_scope: "panel", comic_panel_id: "p2" }),
    ];
    const groups = core.computeBubbleMergeGroups(items, {
        panelKey: item => core.bubblePanelKey(item, "comic"),
        overlaps: () => true,
    });
    assert.equal(groups.size, 0);
}

// 4. Ключи панели.
assert.equal(core.bubblePanelKey({ comic_scope: "panel", comic_panel_id: "p1", comic_stack: "below_image" }, "comic"), "c:p1:below");
assert.equal(core.bubblePanelKey({ comic_scope: "panel", comic_panel_id: "p1" }, "comic"), "c:p1:above");
assert.equal(core.bubblePanelKey({ comic_scope: "free" }, "comic"), "c:page");
assert.equal(core.bubblePanelKey({ general_comic_scope: "panel", general_comic_panel_id: "g1" }, "general"), "g:g1");
assert.equal(core.bubblePanelKey({ general_comic_scope: "page" }, "general"), "g:page");
assert.equal(core.bubblePanelKey({}, "single"), "single");

// 5. Константы и вырожденный вход.
assert.equal(core.MERGE_MIN_OVERLAP_RATIO, 0.002);
assert.equal(core.MAX_BODY_MASK_SIDE, 256);
assert.equal(core.computeBubbleMergeGroups([], {}).size, 0);
assert.equal(core.computeBubbleMergeGroups([bubble("a")], { overlaps: () => true }).size, 0);

console.log("bubble_merge_core_test: OK");
