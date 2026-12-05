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
    assert.deepEqual(pageErrors, []);
    console.log("bubble_merge_browser_smoke: OK");
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
})().catch(error => { console.error(error); process.exit(1); });
