"use strict";
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const path = require("node:path");
let chromium;
try { ({ chromium } = require("playwright")); }
catch { console.log("bubble_merge_browser_smoke: SKIP (playwright unavailable)"); process.exit(0); }

const PROJECT_ID = "project:22222222-2222-4222-8222-222222222222";

async function renderPair(page, mergeOverlap) {
  return page.evaluate(merge => {
    state.elements.length = 0;
    const first = defaultBubble("base-oval");
    first.x = 100; first.y = 100; first.tail = "none"; first.comic_scope = "free"; first.general_comic_scope = "page";
    const second = defaultBubble("base-oval");
    second.x = 300; second.y = 140; second.tail = "none"; second.comic_scope = "free"; second.general_comic_scope = "page";
    first.merge_overlap = merge; second.merge_overlap = merge;
    state.elements.push(first, second);
    setSelection([]);
    state.backgroundVisible = false;
    renderCanvas();
    const probe = item => {
      const points = sampleBubblePoints(item, item.w, item.h, 28).filter(point => Math.abs(point.y - item.h / 2) < 12);
      const left = Math.min(...points.map(point => point.x));
      return { x: Math.round(item.x + left - 6), y: Math.round(item.y + item.h / 2 - 14), w: 5, h: 28 };
    };
    return { first: probe(first), second: probe(second), groups: typeof bubbleMergeInfo === "undefined" ? -1 : bubbleMergeInfo.size };
  }, mergeOverlap);
}

async function darkPixels(page, rect) {
  return page.evaluate(({ x, y, w, h }) => {
    const data = canvas.getContext("2d").getImageData(x, y, w, h).data;
    let count = 0;
    for (let index = 0; index < data.length; index += 4) {
      if (data[index + 3] >= 200 && data[index] < 80 && data[index + 1] < 80 && data[index + 2] < 80) count++;
    }
    return count;
  }, rect);
}

async function checkboxChecks(page) {
  return page.evaluate(() => {
    state.elements.length = 0;
    const bubble = defaultBubble("base-oval");
    bubble.x = 100; bubble.y = 100; bubble.tail = "none"; bubble.comic_scope = "free"; bubble.general_comic_scope = "page";
    const legacy = defaultBubble("base-oval");
    legacy.x = 300; legacy.y = 140; legacy.tail = "none"; legacy.shape = "dialogue";
    const dialogue = defaultBubble("rpg-dialogue-box-no-marker");
    state.elements.push(bubble, legacy, dialogue);
    const rowHidden = item => {
      setSelection([item.id], item.id);
      syncProperties();
      return document.getElementById("mergeOverlapRow").hidden;
    };
    const bubbleRowHidden = rowHidden(bubble);
    document.querySelector("#mergeOverlapRow input").click();
    const layout = JSON.parse(currentLayoutJson());
    return {
      bubbleRowHidden,
      toggled: bubble.merge_overlap === true,
      inLayout: layout.elements.find(element => element.id === bubble.id)?.merge_overlap === true,
      legacyRowHidden: rowHidden(legacy),
      dialogueRowHidden: rowHidden(dialogue),
    };
  });
}

async function styleFromParent(page) {
  return page.evaluate(() => {
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.tail = "none";
      bubble.comic_scope = "free";
      bubble.general_comic_scope = "page";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    state.elements.length = 0;
    const parent = makeBubble({ x: 100, y: 100, fill: "#ff0000", stroke: "#0000ff" });
    const child = makeBubble({ x: 300, y: 140, fill: "#00ff00", stroke: "#ffff00" });
    state.elements.push(parent, child);
    state.backgroundVisible = false;
    renderCanvas();
    const context = canvas.getContext("2d");
    const pixel = (x, y) => Array.from(context.getImageData(x, y, 1, 1).data);
    return {
      groups: bubbleMergeInfo.size,
      parentId: bubbleMergeInfo.get(child.id)?.parentId,
      parentElementId: parent.id,
      childFill: pixel(640, 262),
      childFillInner: pixel(560, 262),
    };
  });
}

async function rotatedGeometry(page) {
  return page.evaluate(() => {
    const stripPath = (x0, x1) => [[x0, 0], [x1, 0], [x1, 1], [x0, 1]].map(([x, y]) => ({ x, y, in_x: x, in_y: y, out_x: x, out_y: y }));
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.tail = "none";
      bubble.comic_scope = "free";
      bubble.general_comic_scope = "page";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    const run = (items) => {
      state.elements.length = 0;
      items.forEach(item => state.elements.push(item));
      state.backgroundVisible = false;
      renderCanvas();
      return bubbleMergeInfo.size;
    };
    const left = stripPath(0, 0.4);
    const right = stripPath(0.6, 1);
    return {
      rotatedOverlap: run([
        makeBubble({ x: 250, y: 100, w: 200, h: 200, path_points: left }),
        makeBubble({ x: 150, y: 100, w: 200, h: 200, rotation: 180, path_points: left }),
      ]),
      rotatedApart: run([
        makeBubble({ x: 100, y: 100, w: 200, h: 200, path_points: left }),
        makeBubble({ x: 150, y: 100, w: 200, h: 200, rotation: 180, path_points: left }),
      ]),
      flippedApart: run([
        makeBubble({ x: 100, y: 100, w: 200, h: 200, path_points: left }),
        makeBubble({ x: 100, y: 100, w: 200, h: 200, flip_x: true, path_points: left }),
      ]),
      flippedOverlap: run([
        makeBubble({ x: 100, y: 100, w: 200, h: 200, path_points: left }),
        makeBubble({ x: 0, y: 100, w: 200, h: 200, flip_x: true, path_points: left }),
      ]),
      pathMoved: run([
        makeBubble({ x: 100, y: 100, w: 200, h: 200, path_points: left }),
        makeBubble({ x: 150, y: 100, w: 200, h: 200, path_points: right }),
      ]),
    };
  });
}

async function comicPanelSplit(page) {
  return page.evaluate(() => {
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.tail = "none";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    const run = (items) => {
      state.elements.length = 0;
      items.forEach(item => state.elements.push(item));
      state.backgroundVisible = false;
      renderCanvas();
      return bubbleMergeInfo.size;
    };
    const inPanel = (panelId, x, y) => makeBubble({ x, y, comic_scope: "panel", comic_panel_id: panelId, comic_stack: "above_image" });
    return {
      mode: bubbleMergeMode(),
      differentPanels: run([inPanel("p1", 100, 100), inPanel("p2", 300, 140)]),
      samePanel: run([inPanel("p1", 100, 100), inPanel("p1", 300, 140)]),
    };
  });
}

async function maskCacheInvalidation(page) {
  return page.evaluate(() => {
    const stripPath = (x0, x1) => [[x0, 0], [x1, 0], [x1, 1], [x0, 1]].map(([x, y]) => ({ x, y, in_x: x, in_y: y, out_x: x, out_y: y }));
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.tail = "none";
      bubble.comic_scope = "free";
      bubble.general_comic_scope = "page";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    const left = stripPath(0, 0.4);
    const right = stripPath(0.6, 1);
    state.elements.length = 0;
    const anchor = makeBubble({ x: 2000, y: 100, w: 400, h: 400 });
    const first = makeBubble({ x: 100, y: 100, w: 200, h: 200, path_points: left });
    const second = makeBubble({ x: 150, y: 100, w: 200, h: 200, path_points: left });
    state.elements.push(anchor, first, second);
    state.backgroundVisible = false;
    const reset = () => {
      first.x = 100; first.y = 100; first.w = 200; first.h = 200; first.rotation = 0; first.flip_x = false;
      first.path_points = left.map(point => ({ ...point }));
      second.x = 150; second.y = 100; second.w = 200; second.h = 200; second.rotation = 0; second.flip_x = false;
      second.path_points = left.map(point => ({ ...point }));
    };
    reset(); renderCanvas();
    const baseline = bubbleMergeInfo.size;
    const cacheSize = bubbleBodyMaskCache.size;
    reset(); second.x = 500; renderCanvas();
    const moved = bubbleMergeInfo.size;
    reset(); second.rotation = 180; renderCanvas();
    const rotated = bubbleMergeInfo.size;
    reset(); second.path_points = right.map(point => ({ ...point })); renderCanvas();
    const pathChanged = bubbleMergeInfo.size;
    reset(); first.w = 60; renderCanvas();
    const resized = bubbleMergeInfo.size;
    reset(); renderCanvas();
    const restored = bubbleMergeInfo.size;
    second.merge_overlap = false; renderCanvas();
    return {
      baseline,
      moved,
      rotated,
      pathChanged,
      resized,
      restored,
      cacheSize,
      cacheAfterDrop: bubbleBodyMaskCache.size,
      droppedCached: bubbleBodyMaskCache.has(second.id),
      droppedGroups: bubbleMergeInfo.size,
    };
  });
}
async function chainOfThree(page) {
  return page.evaluate(() => {
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.tail = "none";
      bubble.comic_scope = "free";
      bubble.general_comic_scope = "page";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    state.elements.length = 0;
    const first = makeBubble({ x: 60, y: 60, w: 300, h: 200, fill: "#ff0000" });
    const second = makeBubble({ x: 250, y: 100, w: 300, h: 200, fill: "#00ff00" });
    const third = makeBubble({ x: 440, y: 140, w: 300, h: 200, fill: "#00ffff" });
    state.elements.push(first, second, third);
    state.backgroundVisible = false;
    renderCanvas();
    const probe = item => {
      const points = sampleBubblePoints(item, item.w, item.h, 28).filter(point => Math.abs(point.y - item.h / 2) < 12);
      const left = Math.min(...points.map(point => point.x));
      return { x: Math.round(item.x + left - 6), y: Math.round(item.y + item.h / 2 - 14), w: 5, h: 28 };
    };
    const context = canvas.getContext("2d");
    const pixel = (x, y) => Array.from(context.getImageData(x, y, 1, 1).data);
    return {
      groups: bubbleMergeInfo.size,
      parentId: bubbleMergeInfo.get(third.id)?.parentId,
      firstId: first.id,
      firstProbe: probe(first),
      secondProbe: probe(second),
      thirdProbe: probe(third),
      secondFill: pixel(400, 200),
      thirdFill: pixel(590, 240),
      canvasSize: [canvas.width, canvas.height],
    };
  });
}

async function doubleOutline(page) {
  return page.evaluate(() => {
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.tail = "none";
      bubble.comic_scope = "free";
      bubble.general_comic_scope = "page";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    state.elements.length = 0;
    const parent = makeBubble({ x: 100, y: 100, w: 380, h: 245, stroke_style: "double" });
    const child = makeBubble({ x: 300, y: 140, w: 380, h: 245, stroke_style: "double" });
    state.elements.push(parent, child);
    state.backgroundVisible = false;
    renderCanvas();
    const context = canvas.getContext("2d");
    const edge = item => {
      const points = sampleBubblePoints(item, item.w, item.h, 28).filter(point => Math.abs(point.y - item.h / 2) < 12);
      return Math.round(item.x + Math.min(...points.map(point => point.x)));
    };
    const boundary = edge(parent);
    const rows = [];
    for (let offset = -6; offset <= 6; offset++) {
      const y = Math.round(parent.y + parent.h / 2 + offset);
      const data = context.getImageData(boundary - 15, y, 15, 1).data;
      const kinds = [];
      for (let index = 0; index < 15; index++) {
        const red = data[index * 4], green = data[index * 4 + 1], blue = data[index * 4 + 2], alpha = data[index * 4 + 3];
        if (alpha < 40) continue;
        const kind = (red < 80 && green < 80 && blue < 80) ? "D" : (red > 200 && green > 200 && blue > 200) ? "L" : "?";
        if (kind === "?") continue;
        if (kinds.length && kinds[kinds.length - 1] === kind) continue;
        kinds.push(kind);
      }
      rows.push(kinds.join(""));
    }
    const inner = context.getImageData(edge(child) - 6, Math.round(child.y + child.h / 2 - 14), 5, 28).data;
    let innerDark = 0;
    for (let index = 0; index < inner.length; index += 4) {
      if (inner[index + 3] >= 200 && inner[index] < 80 && inner[index + 1] < 80 && inner[index + 2] < 80) innerDark++;
    }
    return { boundary, rows, innerDark, canvasSize: [canvas.width, canvas.height] };
  });
}

async function tailsAndDots(page) {
  return page.evaluate(() => {
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.comic_scope = "free";
      bubble.general_comic_scope = "page";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    const context = canvas.getContext("2d");
    const pixel = (x, y) => Array.from(context.getImageData(x, y, 1, 1).data);
    const darkIn = (x, y, w, h) => {
      const data = context.getImageData(x, y, w, h).data;
      let count = 0;
      for (let index = 0; index < data.length; index += 4) {
        if (data[index + 3] >= 200 && data[index] < 80 && data[index + 1] < 80 && data[index + 2] < 80) count++;
      }
      return count;
    };
    const greenCount = () => {
      const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
      let count = 0;
      for (let index = 0; index < data.length; index += 4) {
        if (data[index + 3] >= 200 && data[index + 1] > 180 && data[index] < 90 && data[index + 2] < 90) count++;
      }
      return count;
    };
    state.elements.length = 0;
    const parent = makeBubble({ x: 100, y: 100, w: 380, h: 245, fill: "#ff0000" });
    const child = makeBubble({ x: 300, y: 140, w: 380, h: 245, fill: "#00ff00", tail: "bottom-right" });
    state.elements.push(parent, child);
    state.backgroundVisible = false;
    renderCanvas();
    const tip = tailTip(child);
    const tipX = Math.round(child.x + tip.x * child.w);
    const tipY = Math.round(child.y + tip.y * child.h);
    // A point on the tail axis, close to the tip but covered by the fill.
    const axisX = Math.round(child.x + tip.x * child.w * 0.8 + (child.w / 2) * 0.2);
    const axisY = Math.round(child.y + tip.y * child.h * 0.8 + (child.h / 2) * 0.2);
    const tail = { axis: pixel(axisX, axisY), around: darkIn(tipX - 12, tipY - 8, 18, 14), green: greenCount() };
    state.elements.length = 0;
    const dotted = makeBubble({ x: 300, y: 140, w: 380, h: 245, fill: "#00ff00", tail: "bottom-right", tail_style: "dots" });
    state.elements.push(parent, dotted);
    renderCanvas();
    const dots = thoughtTailCircles(dotted, dotted.w, dotted.h)
      .map(circle => pixel(Math.round(dotted.x + circle.x), Math.round(dotted.y + circle.y)));
    return { tail, dots, green: greenCount(), canvasSize: [canvas.width, canvas.height] };
  });
}

async function opacityDensity(page) {
  return page.evaluate(() => {
    const makeBubble = (options) => {
      const bubble = defaultBubble("base-oval");
      bubble.tail = "none";
      bubble.comic_scope = "free";
      bubble.general_comic_scope = "page";
      bubble.merge_overlap = true;
      Object.assign(bubble, options);
      return bubble;
    };
    state.elements.length = 0;
    const parent = makeBubble({ x: 100, y: 100, w: 380, h: 245, opacity: 0.5 });
    const child = makeBubble({ x: 300, y: 140, w: 380, h: 245 });
    state.elements.push(parent, child);
    state.backgroundVisible = false;
    renderCanvas();
    const context = canvas.getContext("2d");
    const parentMask = bubbleBodyMask(parent, 1);
    const childMask = bubbleBodyMask(child, 1);
    const imageData = context.getImageData(0, 0, canvas.width, canvas.height);
    const alphaAt = (x, y) => imageData.data[(y * canvas.width + x) * 4 + 3];
    const maskAt = (mask, x, y) => {
      const column = Math.floor(x - mask.left), row = Math.floor(y - mask.top);
      if (column < 0 || row < 0 || column >= mask.width || row >= mask.height) return 0;
      return mask.data[row * mask.width + column];
    };
    const mode = values => {
      const counts = new Map();
      values.forEach(value => counts.set(value, (counts.get(value) || 0) + 1));
      let best = null, bestCount = 0;
      counts.forEach((count, value) => { if (count > bestCount) { best = value; bestCount = count; } });
      return best;
    };
    const parentOnly = [], childOnly = [], overlap = [];
    for (let row = 0; row < parentMask.height; row++) {
      for (let column = 0; column < parentMask.width; column++) {
        if (!parentMask.data[row * parentMask.width + column]) continue;
        const x = Math.round(parentMask.left + column), y = Math.round(parentMask.top + row);
        (maskAt(childMask, x, y) ? overlap : parentOnly).push(alphaAt(x, y));
      }
    }
    for (let row = 0; row < childMask.height; row++) {
      for (let column = 0; column < childMask.width; column++) {
        if (!childMask.data[row * childMask.width + column]) continue;
        const x = Math.round(childMask.left + column), y = Math.round(childMask.top + row);
        if (!maskAt(parentMask, x, y)) childOnly.push(alphaAt(x, y));
      }
    }
    return {
      parentOnly: mode(parentOnly),
      childOnly: mode(childOnly),
      overlap: mode(overlap),
      canvasSize: [canvas.width, canvas.height],
    };
  });
}

async function dialogueBubbleRenders(page) {
  return page.evaluate(() => {
    state.elements.length = 0;
    const bubble = defaultBubble("base-oval");
    bubble.x = 100; bubble.y = 100; bubble.tail = "none"; bubble.comic_scope = "free"; bubble.general_comic_scope = "page";
    const dialogue = defaultBubble("rpg-dialogue-box-no-marker");
    dialogue.x = 300; dialogue.y = 100;
    state.elements.push(bubble, dialogue);
    state.backgroundVisible = false;
    renderCanvas();
    return { groups: bubbleMergeInfo.size };
  });
}

(async () => {
  const server = spawn(process.env.PYTHON || "python", ["-u", "tests/serve_browser_test.py"], { cwd: path.resolve(__dirname, "..") });
  server.stderr.on("data", () => {});
  let browser;
  try {
    const port = await new Promise((resolve, reject) => {
      let text = "";
      const timer = setTimeout(() => reject(new Error("API test server timeout")), 30000);
      server.stdout.on("data", chunk => {
        text += chunk;
        const found = /SBE_TEST_SERVER=(\d+)/.exec(text);
        if (found) { clearTimeout(timer); resolve(Number(found[1])); }
      });
      server.on("exit", code => { clearTimeout(timer); reject(new Error(`API test server exited ${code}`)); });
    });
    browser = await chromium.launch({ headless: true, ...(process.env.SBE_CHROMIUM_EXECUTABLE ? { executablePath: process.env.SBE_CHROMIUM_EXECUTABLE } : {}) });
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
    const pageErrors = [];
    page.on("pageerror", error => pageErrors.push(error.message));
    await page.goto(`http://127.0.0.1:${port}/speech-bubble-forge/static/project-editor.html?host=forge-project&projectId=${PROJECT_ID}`, { waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => typeof forgeProjectAdapter !== "undefined" && forgeProjectAdapter?.manifest() && hasExplicitSavedLayout && dirtyTrackingEnabled);
    await page.waitForFunction(() => typeof renderCanvas === "function" && typeof defaultBubble === "function");

    const plain = await renderPair(page, false);
    assert.equal(plain.groups, 0, "unflagged bubbles are not grouped");
    assert.ok(await darkPixels(page, plain.second) > 0, "unflagged bubbles keep the inner border");

    const merged = await renderPair(page, true);
    assert.equal(merged.groups, 2, "flagged overlapping bubbles form one group of two");
    assert.equal(await darkPixels(page, merged.second), 0, "flagged overlapping bubbles have no inner border");
    assert.ok(await darkPixels(page, merged.first) > 0, "the merged outline is still drawn");

    const checkbox = await checkboxChecks(page);
    assert.equal(checkbox.bubbleRowHidden, false, "the merge checkbox is visible for a regular bubble");
    assert.equal(checkbox.toggled, true, "clicking the checkbox sets item.merge_overlap");
    assert.equal(checkbox.inLayout, true, "merge_overlap reaches the serialized layout");
    assert.equal(checkbox.legacyRowHidden, true, "the checkbox is hidden for a legacy shape=dialogue bubble");
    assert.equal(checkbox.dialogueRowHidden, true, "the checkbox is hidden for a dialogue preset");
    const style = await styleFromParent(page);
    assert.equal(style.groups, 2, "the flagged pair with different styles forms one group");
    assert.equal(style.parentId, style.parentElementId, "the lower member of the stack is the group parent");
    assert.deepEqual(style.childFill, [255, 0, 0, 255], "the non-first member is filled with the parent colour");
    assert.deepEqual(style.childFillInner, [255, 0, 0, 255], "the non-first member keeps the parent fill colour");

    const geometry = await rotatedGeometry(page);
    assert.equal(geometry.rotatedOverlap, 2, "rotated bodies that intersect are merged");
    assert.equal(geometry.rotatedApart, 0, "bodies that only intersect without rotation are not merged");
    assert.equal(geometry.flippedApart, 0, "a flipped body that moves away is not merged");
    assert.equal(geometry.flippedOverlap, 2, "a flipped body that intersects is merged");
    assert.equal(geometry.pathMoved, 0, "a body moved by a path change is not merged");

    const cache = await maskCacheInvalidation(page);
    assert.equal(cache.baseline, 2, "the cached scene starts merged");
    assert.equal(cache.moved, 0, "moving a flagged member invalidates the cached mask");
    assert.equal(cache.rotated, 0, "rotating a flagged member invalidates the cached mask");
    assert.equal(cache.pathChanged, 0, "changing path_points invalidates the cached mask");
    assert.equal(cache.resized, 0, "resizing a flagged member invalidates the cached mask");
    assert.equal(cache.restored, 2, "restoring the geometry restores the merge");
    assert.equal(cache.cacheSize, 3, "one cached body mask per participant");
    assert.equal(cache.droppedGroups, 0, "a participant that lost the flag no longer merges");
    assert.equal(cache.cacheAfterDrop, 2, "the mask of a dropped participant is pruned");
    assert.equal(cache.droppedCached, false, "a dropped participant leaves no cached mask");

    await page.locator('button[data-editor-mode="comic"]').click();
    await page.waitForFunction(() => activeWorkspace === "comic" && comicEditor?.isActive?.() === true);
    const comic = await comicPanelSplit(page);
    assert.equal(comic.mode, "comic", "the comic workspace drives the merge panel mode");
    assert.equal(comic.differentPanels, 0, "flagged bubbles in different comic panels are not merged");
    assert.equal(comic.samePanel, 2, "flagged bubbles in the same comic panel are merged");
    await page.locator('button[data-editor-mode="single"]').click();
    await page.waitForFunction(() => activeWorkspace === "single");
    const dialogue = await dialogueBubbleRenders(page);
    assert.equal(dialogue.groups, 0, "a dialogue bubble is not a merge participant");

    const chain = await chainOfThree(page);
    assert.equal(chain.groups, 3, "three flagged overlapping bubbles form one group of three");
    assert.equal(chain.parentId, chain.firstId, "the lowest member of the stack is the group parent");
    assert.equal(await darkPixels(page, chain.secondProbe), 0, "the chain has no inner frame at the first junction");
    assert.equal(await darkPixels(page, chain.thirdProbe), 0, "the chain has no inner frame at the second junction");
    assert.ok(await darkPixels(page, chain.firstProbe) > 0, "the merged chain keeps its outer contour");
    assert.deepEqual(chain.secondFill, [255, 0, 0, 255], "the second member of the chain takes the parent fill");
    assert.deepEqual(chain.thirdFill, [255, 0, 0, 255], "the third member of the chain takes the parent fill");

    const doubleStyle = await doubleOutline(page);
    assert.ok(doubleStyle.rows.length > 0, "the double outline is measured on the canvas");
    doubleStyle.rows.forEach(row => {
      assert.equal(row, "DLD", "the union outline keeps the dark / light / dark bands outside the union");
    });
    assert.equal(doubleStyle.innerDark, 0, "the double outline leaves no inner frame");

    const tails = await tailsAndDots(page);
    assert.deepEqual(tails.tail.axis, [255, 0, 0, 255], "the tail of the child takes the parent fill");
    assert.ok(tails.tail.around > 0, "the union outline wraps around the tail tip");
    assert.equal(tails.tail.green, 0, "the fill colour of the child is never drawn");
    assert.deepEqual(tails.dots, [[255, 0, 0, 255], [255, 0, 0, 255]], "the thought dots take the parent fill");
    assert.equal(tails.green, 0, "the fill colour of the child is never drawn next to the thought dots");

    const opacity = await opacityDensity(page);
    assert.ok(
      Math.abs(opacity.parentOnly - opacity.childOnly) <= 1,
      "the merged figure is equally dense in the parent-only and the child-only zone"
    );
    assert.ok(opacity.overlap > opacity.parentOnly, "the overlap zone of the merged figure is denser");

    assert.deepEqual(pageErrors, []);
    console.log("bubble_merge_browser_smoke: OK");
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
})().catch(error => { console.error(error); process.exit(1); });
