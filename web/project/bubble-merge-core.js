(function (root, factory) {
    const api = factory();
    if (typeof module === "object" && module.exports) module.exports = api;
    if (root) root.SpeechBubbleBubbleMergeCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
    "use strict";

    const MERGE_MIN_OVERLAP_RATIO = 0.002;
    const MAX_BODY_MASK_SIDE = 256;

    function bubblePanelKey(item, mode) {
        if (mode === "general") {
            return item.general_comic_scope === "panel" ? `g:${String(item.general_comic_panel_id || "")}` : "g:page";
        }
        if (mode === "comic") {
            if (item.comic_scope !== "panel") return "c:page";
            return `c:${String(item.comic_panel_id || "")}:${item.comic_stack === "below_image" ? "below" : "above"}`;
        }
        return "single";
    }

    function computeBubbleMergeGroups(participants, options = {}) {
        const panelKey = typeof options.panelKey === "function" ? options.panelKey : () => "single";
        const overlaps = typeof options.overlaps === "function" ? options.overlaps : () => false;
        const list = (Array.isArray(participants) ? participants : []).filter(item => item && item.id != null);
        const parentOf = new Map();
        const positionOf = new Map();
        list.forEach((item, index) => { parentOf.set(item.id, item.id); positionOf.set(item.id, index); });
        const find = id => {
            let root = id;
            while (parentOf.get(root) !== root) root = parentOf.get(root);
            let current = id;
            while (parentOf.get(current) !== root) { const next = parentOf.get(current); parentOf.set(current, root); current = next; }
            return root;
        };
        for (let first = 0; first < list.length; first++) {
            for (let second = first + 1; second < list.length; second++) {
                const a = list[first], b = list[second];
                if (panelKey(a) !== panelKey(b) || !overlaps(a, b)) continue;
                const rootA = find(a.id), rootB = find(b.id);
                if (rootA === rootB) continue;
                if (positionOf.get(rootA) < positionOf.get(rootB)) parentOf.set(rootB, rootA);
                else parentOf.set(rootA, rootB);
            }
        }
        const membersByRoot = new Map();
        for (const item of list) {
            const root = find(item.id);
            if (!membersByRoot.has(root)) membersByRoot.set(root, []);
            membersByRoot.get(root).push(item);
        }
        const result = new Map();
        for (const members of membersByRoot.values()) {
            if (members.length < 2) continue;
            const parent = members[0];
            const groupId = `merge:${parent.id}`;
            for (const member of members) result.set(member.id, { groupId, isFirst: member === parent, parentId: parent.id, members });
        }
        return result;
    }

    return Object.freeze({ MERGE_MIN_OVERLAP_RATIO, MAX_BODY_MASK_SIDE, bubblePanelKey, computeBubbleMergeGroups });
});
