(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.SpeechBubbleBubbleMergeCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const MERGE_MIN_OVERLAP_RATIO = 0.002;
  const MAX_BODY_MASK_SIDE = 256;

  // Keep the document-space paths and scanline rules in renderer.py in sync.
  // Rendering and antialiasing stay independent of the overlap decision.
  function bodyPolygons(item, w, h) {
    const path = item.path_points;
    if (Array.isArray(path) && path.length >= 3) {
      const points = [];
      for (const [index, a] of path.entries()) {
        const d = path[(index + 1) % path.length];
        for (let step = 0; step < 16; step++) {
          const t = step / 16, u = 1 - t;
          const sample = (start, out, end, into) =>
            u*u*u*start + 3*u*u*t*(out ?? start) + 3*u*t*t*(into ?? end) + t*t*t*end;
          points.push([w * sample(a.x, a.out_x, d.x, d.in_x), h * sample(a.y, a.out_y, d.y, d.in_y)]);
        }
      }
      return [points];
    }
    const arc = (cx, cy, rx, ry, start, turn, count) => Array.from({ length: count }, (_, i) => {
      const angle = (start + turn * i / count) * Math.PI * 2;
      return [cx + rx * Math.cos(angle), cy + ry * Math.sin(angle)];
    });
    const rounded = fraction => {
      const r = Math.min(w,h) * fraction;
      return [[w-r,r],[w-r,h-r],[r,h-r],[r,r]].flatMap(([x,y], i) =>
        Array.from({length:17}, (_,step) => {
          const angle = (i - 1 + step / 16) * Math.PI / 2;
          return [x + r * Math.cos(angle), y + r * Math.sin(angle)];
        }));
    };
    if (item.shape === "rounded_rect") return [rounded(.18)];
    if (item.shape === "cloud" || item.shape === "double_cloud") return [
      rounded(.3), ...[[.2,.45,.24,.3],[.43,.3,.28,.35],[.7,.35,.28,.36]].map(
        ([x,y,rx,ry]) => arc(w*x,h*y,w*rx,h*ry,0,1,96)),
    ];
    if (item.shape === "spike") return [Array.from({length:48}, (_, i) => {
      const angle = (i / 48 - .25) * Math.PI * 2, r = i % 2 ? .46 : .56;
      return [w * (.5 + r * Math.cos(angle)), h * (.5 + r * Math.sin(angle))];
    })];
    return [arc(w/2,h/2,w/2,h/2,0,1,96)];
  }

  function bodyGeometry(item) {
    const x = Number(item.x) || 0, y = Number(item.y) || 0;
    const w = Math.max(1, Number(item.w) || 1), h = Math.max(1, Number(item.h) || 1);
    const angle = (Number(item.rotation) || 0) * Math.PI / 180;
    const cos = Math.cos(angle), sin = Math.sin(angle);
    const polygons = bodyPolygons(item,w,h).map(path => path.map(([px,py]) => {
      const dx = (px-w/2) * (item.flip_x ? -1 : 1), dy = (py-h/2) * (item.flip_y ? -1 : 1);
      return [x+w/2+dx*cos-dy*sin,y+h/2+dx*sin+dy*cos];
    })).filter(path => path.every(([x,y]) => Number.isFinite(x) && Number.isFinite(y)));
    const points = polygons.flat(), xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const span = points.length ? Math.max(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys)) : 0;
    return {polygons,span};
  }

  function bodyMask(geometry, scale) {
    // An unrepresentable grid cannot contain a measurable body.
    if (!scale || !geometry.polygons.length) return {top:0,bottom:0,rows:[],area:0};
    const snap = n => Math.floor(n * scale * 4096 + .5) / 4096;
    const polygons = geometry.polygons.map(path => path.map(([x,y]) => [snap(x),snap(y)]));
    const edges = polygons.flatMap(path => path.map((a,i) => [a,path[(i+1)%path.length]]))
      .filter(([a,b]) => a[1] !== b[1]);
    const ys = polygons.flat().map(point => point[1]);
    const top = Math.ceil(Math.min(...ys) - .5), bottom = Math.ceil(Math.max(...ys) - .5);
    if (!Number.isSafeInteger(top) || !Number.isSafeInteger(bottom)) return {top:0,bottom:0,rows:[],area:0};
    const rows = [];
    let area = 0;
    for (let row = top; row < bottom; row++) {
      const y = row + .5, crossings = [];
      for (const [[ax,ay],[bx,by]] of edges) {
        if (y < Math.min(ay,by) || y >= Math.max(ay,by)) continue;
        const x = ax + (bx-ax) * (y-ay) / (by-ay);
        const cell = Math.ceil(Math.floor(x * 4096 + .5) / 4096 - .5);
        crossings.push([cell,by > ay ? 1 : -1]);
      }
      crossings.sort((a,b) => a[0]-b[0]);
      const spans = [];
      let from = 0, winding = 0;
      for (const [to, direction] of crossings) {
        if (winding && to > from) { spans.push([from,to]); area += to-from; }
        from = to;
        winding += direction;
      }
      rows.push(spans);
    }
    return { top, bottom, rows, area };
  }

  function bodiesOverlap(first, second) {
    const smaller = Math.min(first.area,second.area);
    if (!smaller) return false;
    let common = 0;
    for (let row = Math.max(first.top,second.top); row < Math.min(first.bottom,second.bottom); row++) {
      const a = first.rows[row-first.top], b = second.rows[row-second.top];
      let i = 0, j = 0;
      while (i < a.length && j < b.length) {
        common += Math.max(0,Math.min(a[i][1],b[j][1])-Math.max(a[i][0],b[j][0]));
        if (a[i][1] < b[j][1]) i++; else j++;
      }
      if (common / smaller >= MERGE_MIN_OVERLAP_RATIO) return true;
    }
    return false;
  }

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

  return Object.freeze({ MERGE_MIN_OVERLAP_RATIO, MAX_BODY_MASK_SIDE, bodyGeometry, bodyMask, bodiesOverlap, bubblePanelKey, computeBubbleMergeGroups });
});
