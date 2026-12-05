# Слияние пересекающихся баблов — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Баблы с флажком `merge_overlap`, чьи тела пересекаются в одной панели, рисуются одной фигурой без внутренних рамок; стиль берётся с нижнего в стопке члена группы.

**Architecture:** Чистая функция группировки живёт в новом UMD-модуле `web/project/bubble-merge-core.js`. `web/project/editor-shell.js` добавляет флаг, растровый тест пересечения тел и раздельную отрисовку группы: тень и обводка из объединённой маски у нижнего члена, заливка у каждого члена. `speech_bubble_forge/renderer.py` повторяет то же поведение для Pillow-экспорта.

**Tech Stack:** Vanilla JS без сборки (классические скрипты), Canvas 2D, Node 22, Playwright + Chromium для смоука, Python 3.10+ и Pillow.

## Global Constraints

- Новых зависимостей и сборки нет; модули — только в существующем UMD-стиле.
- Флаг бабла: `merge_overlap` (boolean), по умолчанию `false`.
- `MERGE_MIN_OVERLAP_RATIO = 0.002`, `MAX_BODY_MASK_SIDE = 256`, экспортируются из `web/project/bubble-merge-core.js`.
- Родитель группы — первый в `state.elements` член. От него берутся `stroke`, `stroke_width`, `stroke_style`, `fill`, `shadow_enabled`, `shadow_color`, `shadow_x`, `shadow_y`, `shadow_blur`, `opacity`.
- Dialogue-панели не участвуют: в JS `shape === "dialogue"` или `isDialoguePreset(PRESET_BY_ID.get(item.preset_id))`; в Python `shape == "dialogue"` или непустой `dialogue_style`.
- Legacy-страница `web/speech-bubble-editor.html` не меняется.
- Отступы: 4 пробела в `web/project/editor-shell.js` и в Python (`speech_bubble_forge/renderer.py`, `tests/*.py`); новые файлы `web/project/*.js` и `tests/*.cjs` — 2 пробела, как у соседних модулей (`general-comic-core.js`, `project-schema.js`) и существующих тестов. UTF-8 без BOM, LF.
- Коммиты — точечными путями, без `git add -A`, без пуша. Разрешение получено 2026-12-05: коммитить после каждой задачи, первым — сам план.
- Спека: `docs/superpowers/specs/2026-12-05-bubble-merge-design.md`.
- Режим для ключа панели: в JS `generalComicEditor.isActive()` → `"general"`, `comicEditor.isActive()` → `"comic"`, иначе `"single"`. В Python то же самое из `layout["active_workspace"]`: `"comic_layout"` → `"general"`, `"comic"` → `"comic"`, иначе `"single"`. Проверено: `active_workspace` и `merge_overlap` доходят до `renderer.parse_layout` через `api._validate_layout` без потерь.
- Команды в плане записаны в bash-стиле. На Windows выполнять в PowerShell; для гейта с браузером сначала задать `$env:NODE_PATH = Join-Path $env:TEMP 'sbe-browser\node_modules'`. Гейт прогоняет все `tests/*browser_smoke.cjs` (включая существующий `project_editor_browser_smoke.cjs`) и все `tests/*_test.cjs` (включая HTML-разбирающие `forge_ui_parity_test.cjs`, `project_editor_integration_test.cjs`, `comic_panel_editor_0710_crop_modes_test.cjs`, `quick_retouch_*`).

---

### Task 1: Модуль группировки и Node-тест

**Files:**
- Create: `web/project/bubble-merge-core.js`
- Test: `tests/bubble_merge_core_test.cjs`

**Interfaces:**
- Consumes: ничего.
- Produces: глобальный `SpeechBubbleBubbleMergeCore` (в Node — `require("../web/project/bubble-merge-core.js")`) с экспортами:
  - `MERGE_MIN_OVERLAP_RATIO: number` = 0.002
  - `MAX_BODY_MASK_SIDE: number` = 256
  - `bubblePanelKey(item, mode) => string`, где `mode` — `"general"`, `"comic"` или `"single"`
  - `computeBubbleMergeGroups(participants, { panelKey, overlaps }) => Map<id, { groupId: string, isFirst: boolean, parentId: string, members: item[] }>`. `participants` — массив баблов в порядке стопки, нижний первым. Группы из одного участника в результат не попадают. `members[0]` — родитель.

- [ ] **Step 1: Написать падающий тест**

Создать `tests/bubble_merge_core_test.cjs`:

```js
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
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `node tests/bubble_merge_core_test.cjs`

Expected: FAIL — `Cannot find module '../web/project/bubble-merge-core.js'`.

- [ ] **Step 3: Создать модуль**

Создать `web/project/bubble-merge-core.js`:

```js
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
```

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run: `node tests/bubble_merge_core_test.cjs`

Expected: PASS — `bubble_merge_core_test: OK`.

- [ ] **Step 5: Коммит**

```bash
git add web/project/bubble-merge-core.js tests/bubble_merge_core_test.cjs
git commit -m "Add bubble merge grouping core module"
```

### Task 2: Флаг `merge_overlap` и чекбокс в свойствах

**Files:**
- Modify: `web/project/editor-shell.js` — `defaultBubble` (около строки 1160), ветка `bubble` / `shape` в `normalizeLoadedElement` (около строки 1256), `syncProperties` (около строки 2609), словарь `FORGE_UI_TRANSLATIONS` (около строки 3199)
- Modify: `web/project-editor.html` — блок `#bubbleProps`, сразу после подписи Outline Style
- Test: `tests/bubble_merge_flag_test.cjs`

**Interfaces:**
- Consumes: ничего из Task 1.
- Produces: поле `item.merge_overlap` (boolean) у каждого бабла; элемент `#mergeOverlapRow` с чекбоксом `data-key="merge_overlap"` внутри `#bubbleProps`; пара перевода `["重なる吹き出しを結合","Merge with overlapping bubbles"]`. Отдельная привязка чекбокса не нужна: `applyPropertyControl` (`editor-shell.js:3115`) уже пишет `item[key] = input.checked` для любого `data-key`, а `syncProperties` (`editor-shell.js:2676`) читает значение обратно. Спека просит чекбокс «рядом с Enable Drop Shadow»: у баблов этот чекбокс лежит в общем блоке `#shadowEffects` ниже `#bubbleProps`, поэтому строка добавляется в `#bubbleProps` сразу после Outline Style — та же панель свойств, а блок скрывается для не-баблов и dialogue-панелей. Правило dialogue вынесено в общую функцию `isDialoguePanelItem(item)` (`item?.shape === "dialogue" || isDialoguePreset(PRESET_BY_ID.get(item?.preset_id))`): её использует и строка свойств, и фильтр участников в Task 3, чтобы настройка не оставалась видимой у баблов, которые в слиянии не участвуют.

- [ ] **Step 1: Написать падающий тест**

Создать `tests/bubble_merge_flag_test.cjs`:

```js
const assert = require("node:assert/strict");
const fs = require("node:fs");

const shell = fs.readFileSync("web/project/editor-shell.js", "utf8");
const html = fs.readFileSync("web/project-editor.html", "utf8");

assert.match(shell, /merge_overlap:false/);
assert.match(shell, /item\.merge_overlap=item\.merge_overlap===true/);
assert.match(shell, /getElementById\("mergeOverlapRow"\)/);
assert.match(shell, /\["重なる吹き出しを結合","Merge with overlapping bubbles"\]/);
assert.match(html, /<label id="mergeOverlapRow" class="compact-check"><input data-key="merge_overlap" type="checkbox"><span>Merge with overlapping bubbles<\/span><\/label>/);

console.log("bubble_merge_flag_test: OK");
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `node tests/bubble_merge_flag_test.cjs`

Expected: FAIL — `The input did not match the regular expression /merge_overlap:false/`.

- [ ] **Step 3: Внести правки**

1. `web/project/editor-shell.js`, `defaultBubble`. Заменить:

```js
path_source:"preset",user_modified_path:false,visible:true};
```

на:

```js
path_source:"preset",user_modified_path:false,merge_overlap:false,visible:true};
```

2. `web/project/editor-shell.js`, `normalizeLoadedElement`. Заменить:

```js
          item.type="bubble";
          item.path_points=normalizedLayoutPathPoints(item.path_points);
```

на:

```js
          item.type="bubble";
          item.merge_overlap=item.merge_overlap===true;
          item.path_points=normalizedLayoutPathPoints(item.path_points);
```

3. `web/project/editor-shell.js`, `syncProperties`. Заменить:

```js
document.getElementById("bubbleProps").hidden=multiple||item?.type!=="bubble";
```

на:

```js
document.getElementById("bubbleProps").hidden=multiple||item?.type!=="bubble";const mergeOverlapRow=document.getElementById("mergeOverlapRow");if(mergeOverlapRow)mergeOverlapRow.hidden=multiple||!item||item.type!=="bubble"||isDialoguePanelItem(item);
```

4. `web/project/editor-shell.js`, `FORGE_UI_TRANSLATIONS`. Заменить:

```js
["ドロップシャドウを有効化","Enable Drop Shadow"]
```

на:

```js
["ドロップシャドウを有効化","Enable Drop Shadow"],["重なる吹き出しを結合","Merge with overlapping bubbles"]
```

5. `web/project-editor.html`, блок `#bubbleProps`. Заменить:

```html
          <label>Outline Style<select data-key="stroke_style"><option value="solid">Solid</option><option value="double">Double</option></select></label>
```

на:

```html
          <label>Outline Style<select data-key="stroke_style"><option value="solid">Solid</option><option value="double">Double</option></select></label>
          <label id="mergeOverlapRow" class="compact-check"><input data-key="merge_overlap" type="checkbox"><span>Merge with overlapping bubbles</span></label>
```

6. `web/project/editor-shell.js`, рядом с `isDialoguePreset`. Заменить:

```js
    function isDialoguePreset(preset){return Boolean(preset?.shape==="dialogue"||preset?.render_mode||preset?.dialogue_style);}
```

на:

```js
    function isDialoguePreset(preset){return Boolean(preset?.shape==="dialogue"||preset?.render_mode||preset?.dialogue_style);}
    function isDialoguePanelItem(item){return item?.shape==="dialogue"||isDialoguePreset(PRESET_BY_ID.get(item?.preset_id));}
```

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run: `node tests/bubble_merge_flag_test.cjs`

Expected: PASS — `bubble_merge_flag_test: OK`.

- [ ] **Step 5: Проверить синтаксис**

Run: `node --check web/project/editor-shell.js`

Expected: код выхода 0, без вывода.

- [ ] **Step 6: Коммит**

```bash
git add web/project/editor-shell.js web/project-editor.html tests/bubble_merge_flag_test.cjs
git commit -m "Add merge_overlap flag and properties checkbox"
```

### Task 3: Группировка и отрисовка в Canvas, Playwright-смоук

**Files:**
- Modify: `web/project-editor.html` — тег скрипта сразу после строки 18
- Modify: `web/project/editor-shell.js` — ссылка на модуль в начале файла; новые функции перед `drawShape`; замена `drawShape`; вызов в `renderCanvas`
- Test: `tests/bubble_merge_browser_smoke.cjs`

**Interfaces:**
- Consumes: `SpeechBubbleBubbleMergeCore` (Task 1), `item.merge_overlap` и `isDialoguePanelItem(item)` (Task 2).
- Produces: модульная переменная `bubbleMergeInfo: Map<id, { groupId, isFirst, parentId, members }>` и функции `updateBubbleMergeGroups()`, `isBubbleMergeParticipant(item)`, `bubbleMergeMode()`, `bubbleLocalToDocument(item, localX, localY, w, h)`, `bubbleBodyMask(item, scale)`, `bubbleBodiesOverlap(first, second)`, `bubbleUnionMask(members, styleItem)`, `bubbleLayerSet(source, styleItem, shadowEnabled, shadowX, shadowY, shadowBlur)`.

**Решения человека по итогам ревью Task 3 (2026-12-05):**

1. `updateBubbleMergeGroups()` получает кэш масок тел между кадрами — осознанное отклонение от дословного кода Step 4. Маска тела зависит только от `x`, `y`, `w`, `h`, `rotation`, `flip_x`, `flip_y`, `path_points` (включая ручки `in_*` / `out_*`), `shape` (когда точек пути меньше трёх) и масштаба маски; устаревшая маска недопустима. Группы по-прежнему пересчитываются в начале каждого `renderCanvas()`. Замер до правки (headless Chromium, `base-oval` 380×245): 2.6 мс на кадр при 2 флагнутых баблах, 15.1 мс при 10, 35.0 мс при 20.
2. Смоук `tests/bubble_merge_browser_smoke.cjs` расширяется тремя кейсами сверх текста Step 1: стиль берётся с нижнего в стопке члена группы; поворот и отражение учитываются в маске тела; баблы из разных панелей не сливаются при активном режиме Comic. Продакшн-код этими кейсами не затрагивается.

- [ ] **Step 1: Написать падающий смоук-тест**

Смоук требует Playwright и Chromium. Они уже установлены во временный каталог `%TEMP%\sbe-browser` (Chromium 159.0.8154.6 запускается), поэтому перед запуском задать `$env:NODE_PATH = Join-Path $env:TEMP 'sbe-browser\node_modules'`. Если модуль всё же не найден, скрипт печатает `SKIP` и выходит с кодом 0 — тогда шаги 2 и 7 нельзя выполнить локально, и это нужно явно сообщить.

Создать `tests/bubble_merge_browser_smoke.cjs`:

```js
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
```

- [ ] **Step 2: Запустить смоук и убедиться, что он падает**

Run: `node tests/bubble_merge_browser_smoke.cjs`

Expected: FAIL — `AssertionError: unflagged bubbles are not grouped: -1 !== 0`. Переменной `bubbleMergeInfo` ещё нет, поэтому `groups` равен -1.

- [ ] **Step 3: Подключить модуль в HTML**

В `web/project-editor.html` заменить:

```html
  <script src="./project/general-comic-core.js?v=forge-project-0710-crop-1"></script>
```

на:

```html
  <script src="./project/general-comic-core.js?v=forge-project-0710-crop-1"></script>
  <script src="./project/bubble-merge-core.js?v=1.2.0"></script>
```

- [ ] **Step 4: Добавить ссылку на модуль и функции группировки**

В `web/project/editor-shell.js` заменить:

```js
const uiText=(ja,en)=>uiEnglish()?en:ja;
```

на:

```js
const uiText=(ja,en)=>uiEnglish()?en:ja;
const BubbleMergeCore = globalThis.SpeechBubbleBubbleMergeCore || null;
```

Затем вставить следующий блок непосредственно перед строкой `    function drawShape(item){`:

```js
    let bubbleMergeInfo=new Map();
    function bubbleMergeMode(){return generalComicEditor?.isActive()?"general":comicEditor?.isActive()?"comic":"single";}
    function isBubbleMergeParticipant(item){if(!item||item.type!=="bubble"||item.visible===false||item.merge_overlap!==true)return false;return !isDialoguePanelItem(item);}
    function bubbleLocalToDocument(item,localX,localY,w,h){
      const angle=(Number(item.rotation)||0)*Math.PI/180,cos=Math.cos(angle),sin=Math.sin(angle),px=(localX-w/2)*(item.flip_x?-1:1),py=(localY-h/2)*(item.flip_y?-1:1);
      return {x:(Number(item.x)||0)+w/2+px*cos-py*sin,y:(Number(item.y)||0)+h/2+px*sin+py*cos};
    }
    function bubbleBodyMask(item,scale){
      const x=Number(item.x)||0,y=Number(item.y)||0,w=Math.max(1,Number(item.w)||1),h=Math.max(1,Number(item.h)||1),points=sampleBubblePoints(item,w,h,28).map(point=>bubbleLocalToDocument(item,point.x,point.y,w,h));
      let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
      for(const point of points){minX=Math.min(minX,point.x);maxX=Math.max(maxX,point.x);minY=Math.min(minY,point.y);maxY=Math.max(maxY,point.y);}
      const width=Math.max(1,Math.ceil((maxX-minX)*scale)),height=Math.max(1,Math.ceil((maxY-minY)*scale)),surface=document.createElement("canvas");surface.width=width;surface.height=height;
      const target=surface.getContext("2d");target.setTransform(scale,0,0,scale,-minX*scale,-minY*scale);target.translate(x+w/2,y+h/2);target.rotate((Number(item.rotation)||0)*Math.PI/180);target.scale(item.flip_x?-1:1,item.flip_y?-1:1);target.translate(-w/2,-h/2);target.fillStyle="#fff";traceBubbleBody(target,item,w,h);target.fill();
      const pixels=target.getImageData(0,0,width,height).data,data=new Uint8Array(width*height);let area=0;
      for(let index=0;index<data.length;index++){if(pixels[index*4+3]>=128){data[index]=1;area++;}}
      return {left:minX,top:minY,right:minX+width/scale,bottom:minY+height/scale,scale,width,height,data,area};
    }
    function bubbleBodiesOverlap(first,second){
      if(!first||!second||!first.area||!second.area)return false;
      const scale=first.scale,left=Math.max(first.left,second.left),top=Math.max(first.top,second.top),right=Math.min(first.right,second.right),bottom=Math.min(first.bottom,second.bottom);
      if(right<=left||bottom<=top)return false;
      const startX=Math.max(0,Math.ceil((left-first.left)*scale)),endX=Math.min(first.width,Math.floor((right-first.left)*scale)),startY=Math.max(0,Math.ceil((top-first.top)*scale)),endY=Math.min(first.height,Math.floor((bottom-first.top)*scale));
      let count=0;
      for(let row=startY;row<endY;row++){
        const otherRow=Math.floor((first.top+(row+.5)/scale-second.top)*scale);if(otherRow<0||otherRow>=second.height)continue;
        const firstOffset=row*first.width,secondOffset=otherRow*second.width;
        for(let column=startX;column<endX;column++){
          const otherColumn=Math.floor((first.left+(column+.5)/scale-second.left)*scale);if(otherColumn<0||otherColumn>=second.width)continue;
          if(first.data[firstOffset+column]&&second.data[secondOffset+otherColumn])count++;
        }
      }
      return count/Math.min(first.area,second.area)>=BubbleMergeCore.MERGE_MIN_OVERLAP_RATIO;
    }
    function updateBubbleMergeGroups(){
      bubbleMergeInfo=new Map();
      if(!BubbleMergeCore)return;
      const participants=state.elements.filter(isBubbleMergeParticipant);
      if(participants.length<2)return;
      const mode=bubbleMergeMode();let biggest=1;
      for(const item of participants){const w=Math.max(1,Number(item.w)||1),h=Math.max(1,Number(item.h)||1),angle=(Number(item.rotation)||0)*Math.PI/180;biggest=Math.max(biggest,w*Math.abs(Math.cos(angle))+h*Math.abs(Math.sin(angle)),w*Math.abs(Math.sin(angle))+h*Math.abs(Math.cos(angle)));}
      const scale=Math.min(1,BubbleMergeCore.MAX_BODY_MASK_SIDE/biggest),masks=new Map();
      const maskFor=item=>{if(!masks.has(item.id))masks.set(item.id,bubbleBodyMask(item,scale));return masks.get(item.id);};
      bubbleMergeInfo=BubbleMergeCore.computeBubbleMergeGroups(participants,{panelKey:item=>BubbleMergeCore.bubblePanelKey(item,mode),overlaps:(a,b)=>bubbleBodiesOverlap(maskFor(a),maskFor(b))});
    }
    function bubbleUnionMask(members,styleItem){
      const strokeWidth=Math.max(0,Number(styleItem.stroke_width)||0),strokeStyle=styleItem.stroke_style==="double"?"double":"solid",shadowReach=styleItem.shadow_enabled?Math.max(0,Number(styleItem.shadow_blur)||0)*2+Math.max(Math.abs(Number(styleItem.shadow_x)||0),Math.abs(Number(styleItem.shadow_y)||0)):0,outlineReach=strokeStyle==="double"?strokeWidth*2.5:strokeWidth,padding=Math.ceil(outlineReach+shadowReach)+3;
      const shapes=members.map(member=>{const w=Math.max(1,Number(member.w)||1),h=Math.max(1,Number(member.h)||1),tails=allTailGeometries(member,w,h),dots=member.tail_style==="dots"?thoughtTailCircles(member,w,h):[],local=[...sampleBubblePoints(member,w,h,28).map(point=>[point.x,point.y]),...tails.flat(),...dots.flatMap(circle=>[[circle.x-circle.r,circle.y-circle.r],[circle.x+circle.r,circle.y+circle.r]])];return {member,w,h,tails,dots,points:local.map(([lx,ly])=>bubbleLocalToDocument(member,lx,ly,w,h))};});
      let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
      for(const shape of shapes)for(const point of shape.points){minX=Math.min(minX,point.x);maxX=Math.max(maxX,point.x);minY=Math.min(minY,point.y);maxY=Math.max(maxY,point.y);}
      const width=Math.max(1,Math.ceil(maxX-minX+padding*2)),height=Math.max(1,Math.ceil(maxY-minY+padding*2)),mask=document.createElement("canvas");mask.width=width;mask.height=height;const target=mask.getContext("2d");
      target.translate(-minX+padding,-minY+padding);target.fillStyle="#fff";
      for(const shape of shapes){const {member,w,h}=shape,x=Number(member.x)||0,y=Number(member.y)||0;target.save();target.translate(x+w/2,y+h/2);target.rotate((Number(member.rotation)||0)*Math.PI/180);target.scale(member.flip_x?-1:1,member.flip_y?-1:1);target.translate(-w/2,-h/2);for(const points of shape.tails){target.beginPath();target.moveTo(...points[0]);points.slice(1).forEach(point=>target.lineTo(...point));target.closePath();target.fill();}for(const circle of shape.dots){target.beginPath();target.arc(circle.x,circle.y,circle.r,0,Math.PI*2);target.fill();}traceBubbleBody(target,member,w,h);target.fill();target.restore();}
      return {mask,width,height,offsetX:minX-padding,offsetY:minY-padding};
    }
    function bubbleLayerSet(source,styleItem,shadowEnabled,shadowX,shadowY,shadowBlur){
      const strokeWidth=Math.max(0,Number(styleItem.stroke_width)||0),strokeStyle=styleItem.stroke_style==="double"?"double":"solid",shadowLayer=document.createElement("canvas");shadowLayer.width=source.width;shadowLayer.height=source.height;
      if(shadowEnabled){const shadowContext=shadowLayer.getContext("2d");shadowContext.filter=shadowBlur?`blur(${shadowBlur}px)`:"none";shadowContext.drawImage(source,shadowX,shadowY);shadowContext.filter="none";shadowContext.globalCompositeOperation="source-in";shadowContext.fillStyle=styleItem.shadow_color||"#000";shadowContext.fillRect(0,0,source.width,source.height);}
      const outlineLayers=[];if(strokeWidth>0){if(strokeStyle==="double"){outlineLayers.push(dilatedLayer(source,strokeWidth*2.35,styleItem.stroke||"#111"),dilatedLayer(source,strokeWidth*1.45,styleItem.fill||"#fff"),dilatedLayer(source,strokeWidth*.65,styleItem.stroke||"#111"));}else outlineLayers.push(dilatedLayer(source,strokeWidth,styleItem.stroke||"#111"));}
      return {shadowLayer,outlineLayers};
    }
```

- [ ] **Step 5: Заменить `drawShape`**

Заменить функцию `drawShape` целиком — от строки `    function drawShape(item){` до её закрывающей `    }` (сейчас это строки 1512–1519) — на:

```js
    function drawShape(item){
      const preset=PRESET_BY_ID.get(item?.preset_id);if(isDialoguePreset(preset)){drawDialogueShape(item,preset);return;}
      const merge=bubbleMergeInfo.get(item.id),styleItem=merge?(state.elements.find(element=>element.id===merge.parentId)||item):item;
      const x=Number(item.x)||0,y=Number(item.y)||0,w=Math.max(1,Number(item.w)||1),h=Math.max(1,Number(item.h)||1),strokeWidth=Math.max(0,Number(styleItem.stroke_width)||0),strokeStyle=styleItem.stroke_style==="double"?"double":"solid",shadowEnabled=!!styleItem.shadow_enabled,shadowX=Number(styleItem.shadow_x)||0,shadowY=Number(styleItem.shadow_y)||0,shadowBlur=Math.max(0,Number(styleItem.shadow_blur)||0),shadowReach=shadowEnabled?shadowBlur*2+Math.max(Math.abs(shadowX),Math.abs(shadowY)):0,tailSets=allTailGeometries(item,w,h),tailPoints=tailSets.flat(),dotCircles=item.tail_style==="dots"?thoughtTailCircles(item,w,h):[],bodyPoints=sampleBubblePoints(item,w,h,28),xs=[0,w,...bodyPoints.map(point=>point.x),...tailPoints.map(point=>point[0]),...dotCircles.flatMap(circle=>[circle.x-circle.r,circle.x+circle.r])],ys=[0,h,...bodyPoints.map(point=>point.y),...tailPoints.map(point=>point[1]),...dotCircles.flatMap(circle=>[circle.y-circle.r,circle.y+circle.r])],minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys),outlineReach=strokeStyle==="double"?strokeWidth*2.5:strokeWidth,padding=Math.ceil(outlineReach+shadowReach)+3,localWidth=Math.max(1,Math.ceil(maxX-minX+padding*2)),localHeight=Math.max(1,Math.ceil(maxY-minY+padding*2)),offsetX=-minX+padding,offsetY=-minY+padding,opacity=Math.max(0,Math.min(1,finiteOr(styleItem.opacity,1)));
      const mask=document.createElement("canvas");mask.width=localWidth;mask.height=localHeight;const maskContext=mask.getContext("2d");maskContext.translate(offsetX,offsetY);maskContext.fillStyle="#fff";for(const points of tailSets){maskContext.beginPath();maskContext.moveTo(...points[0]);points.slice(1).forEach(point=>maskContext.lineTo(...point));maskContext.closePath();maskContext.fill();}for(const circle of dotCircles){maskContext.beginPath();maskContext.arc(circle.x,circle.y,circle.r,0,Math.PI*2);maskContext.fill();}traceBubbleBody(maskContext,item,w,h);maskContext.fill();
      const fillLayer=dilatedLayer(mask,0,styleItem.fill||"#fff");
      if(merge?.isFirst){
        const union=bubbleUnionMask(merge.members,styleItem),layers=bubbleLayerSet(union.mask,styleItem,shadowEnabled,shadowX,shadowY,shadowBlur);
        ctx.save();ctx.globalAlpha=opacity;if(shadowEnabled)ctx.drawImage(layers.shadowLayer,union.offsetX,union.offsetY);layers.outlineLayers.forEach(layer=>ctx.drawImage(layer,union.offsetX,union.offsetY));ctx.restore();
      }
      ctx.save();ctx.globalAlpha=opacity;ctx.translate(x+w/2,y+h/2);ctx.rotate((Number(item.rotation)||0)*Math.PI/180);ctx.scale(item.flip_x?-1:1,item.flip_y?-1:1);ctx.translate(-w/2,-h/2);
      if(!merge){const layers=bubbleLayerSet(mask,styleItem,shadowEnabled,shadowX,shadowY,shadowBlur);if(shadowEnabled)ctx.drawImage(layers.shadowLayer,minX-padding,minY-padding);layers.outlineLayers.forEach(layer=>ctx.drawImage(layer,minX-padding,minY-padding));}
      ctx.drawImage(fillLayer,minX-padding,minY-padding);drawBubbleDecoration(ctx,item,w,h);ctx.restore();
    }
```

Что изменилось по сравнению со старой функцией: стиль берётся из `styleItem` (родитель группы или сам элемент); у первого члена группы тень и обводка рисуются из объединённой маски в координатах документа; у остальных членов группы собственные тень и обводка не рисуются; заливка и декор рисуются как раньше.

- [ ] **Step 6: Вызвать пересчёт групп в `renderCanvas`**

В `web/project/editor-shell.js` заменить:

```js
      normalizePinnedFrameOrder();
      setCanvasSize(); ctx.clearRect(0,0,state.width,state.height);
```

на:

```js
      normalizePinnedFrameOrder();
      updateBubbleMergeGroups();
      setCanvasSize(); ctx.clearRect(0,0,state.width,state.height);
```

- [ ] **Step 7: Запустить смоук и убедиться, что он проходит**

Run: `node tests/bubble_merge_browser_smoke.cjs`

Expected: PASS — `bubble_merge_browser_smoke: OK`.

- [ ] **Step 8: Прогнать гейт**

Run:
```bash
node --check web/project/editor-shell.js
node --check web/project/bubble-merge-core.js
node tests/bubble_merge_core_test.cjs
node tests/bubble_merge_flag_test.cjs
python tools/validate_repo.py
$env:NODE_PATH = Join-Path $env:TEMP 'sbe-browser\node_modules'; python tools/validate_repo.py --browser
```

Expected: все команды с кодом 0. Без `--browser` смоуки попадают в `browser_skipped`; с `--browser` — `"browser_passed": 6`, `"browser_skipped": 0` (в репозитории шесть `tests/*browser_smoke.cjs`; прежние числа 2 устарели). Второй прогоняет и существующий `project_editor_browser_smoke.cjs`, и HTML-разбирающие `*_test.cjs` — новый тег `<script src>` не должен их сломать.

- [ ] **Step 9: Коммит**

```bash
git add web/project-editor.html web/project/editor-shell.js tests/bubble_merge_browser_smoke.cjs
git commit -m "Render overlapping flagged bubbles as one outline"
```

### Task 4: Паритет Pillow-экспортёра

**Files:**
- Modify: `speech_bubble_forge/renderer.py` — импорт `ImageChops`; новые функции перед `_draw_bubble`; замена тела `_draw_bubble`; ветка баблов в `_render_layer`
- Test: `tests/test_bubble_merge_renderer.py`

**Interfaces:**
- Consumes: ничего из JS-задач.
- Produces (приватные функции `renderer.py`):
  - `_OffsetDraw(draw, left, top, ratio)` — обёртка `ImageDraw` со сдвигом и масштабом
  - `_draw_bubble_body(draw, element, scale, x, y, w, h)`
  - `_bubble_shape_masks(layer_size, element, scale) -> (mask, body_mask)`
  - `_paint_bubble_shadow(layer, mask, element, scale)`, `_paint_bubble_outline(layer, mask, element, scale)`, `_paint_bubble_fill(layer, mask, element)`, `_paint_bubble_decoration(layer, element, scale)`
  - `_bubble_body_bounds(element, scale) -> (left, top, right, bottom)`
  - `_bubble_body_mask_small(element, scale, bounds, ratio) -> {"image", "bounds", "ratio", "area"}`
  - `_masks_overlap(first, second) -> bool`
  - `_bubble_merge_mode(layout) -> str`, `_bubble_panel_key(element, mode) -> str`, `_is_merge_participant(element) -> bool`, `_bubble_merge_groups(elements, scale, mode) -> {id(element): {"parent", "is_first", "members"}}`
  - `_rotated_bubble_mask(layer_size, element, scale)`, `_draw_bubble_group_member(layer, element, group, scale)`

**Решения человека по итогам ревью Task 4 (2026-12-05):**

1. `_bubble_body_mask_small` для повёрнутого элемента: код Step 3 рисовал неповёрнутое тело в повёрнутую рамку, и тело обрезалось (756 px вместо ≈6400 px у 40×400 при повороте 90°). Тело растеризуется в собственных координатах, поворачивается там и переносится в координаты документа; неповёрнутая ветка и `_masks_overlap` — код плана без изменений. Ревью подтвердило, что правка минимальна и соответствует спеке («поворот и отражение элемента применяются к маске») и Canvas.
2. Бюджет 256 px для маски тела тратится в координатах документа, а не в пикселях устройства: при экспорте с `supersample = 2` маска плана покрывала 128×83 px документа против 256×166 px в Canvas, и у порога 0.002 редактор и экспорт могли решить по-разному. Границы и отношение считаются в координатах документа; пиксели устройства получаются умножением на `supersample`.
3. Тесты `tests/test_bubble_merge_renderer.py` дополняются проверкой внешнего контура и тени объединённой фигуры: полоса сразу за внешней границей объединения содержит обводку родителя, а при `shadow_enabled` у родителя — тень. Без неё удаление обводки объединения оставляло все тесты зелёными.
4. Хелпер `_dark_pixels` не использует `Image.getdata()` (удалён в Pillow 14, давал 11 предупреждений): чтение пикселей идёт через `tobytes()`; утверждения тестов не меняются.

- [ ] **Step 1: Написать падающий тест**

Создать `tests/test_bubble_merge_renderer.py`:

```python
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
    return sum(1 for r, g, b, a in crop.getdata() if a >= 200 and r < 80 and g < 80 and b < 80)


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
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `python -m pytest tests/test_bubble_merge_renderer.py -q`

Expected: FAIL — падают четыре теста слияния (`test_flagged_overlapping_bubbles_have_no_inner_border`, `test_flagged_bubbles_in_same_comic_panel_merge`, `test_flagged_bubbles_in_same_general_panel_merge`, `test_missing_active_workspace_treats_all_bubbles_as_one_panel`): внутренняя рамка второго бабла всё ещё рисуется поверх первого. Четыре теста «рамка остаётся» проходят.

- [ ] **Step 3: Добавить импорт и функции группировки**

В `speech_bubble_forge/renderer.py` заменить:

```python
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont
```

на:

```python
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont
```

Вставить перед `def _draw_bubble(layer, element, scale):` следующий блок:

```python
MERGE_MIN_OVERLAP_RATIO = 0.002
MAX_BODY_MASK_SIDE = 256


class _OffsetDraw:
    """ImageDraw wrapper that shifts and scales coordinates for reduced masks."""

    def __init__(self, draw, left, top, ratio):
        self._draw = draw
        self._left = left
        self._top = top
        self._ratio = ratio

    def _point(self, x, y):
        return ((x - self._left) * self._ratio, (y - self._top) * self._ratio)

    def _box(self, box):
        x0, y0, x1, y1 = box
        return (*self._point(x0, y0), *self._point(x1, y1))

    def polygon(self, points, fill=None):
        self._draw.polygon([self._point(px, py) for px, py in points], fill=fill)

    def ellipse(self, box, fill=None):
        self._draw.ellipse(self._box(box), fill=fill)

    def rounded_rectangle(self, box, radius=0, fill=None):
        self._draw.rounded_rectangle(
            self._box(box),
            radius=max(0, int(radius * self._ratio)),
            fill=fill,
        )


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


def _paint_bubble_shadow(layer, mask, element, scale):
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
    _paste_clipped(layer, shadow, shadow_x, shadow_y)


def _paint_bubble_outline(layer, mask, element, scale):
    stroke_width = max(0, int(float(element.get("stroke_width", 4)) * scale))
    if stroke_width <= 0:
        return
    stroke = _rgba(element.get("stroke"), "#111111")
    fill = _rgba(element.get("fill"), "#ffffff")
    if str(element.get("stroke_style") or "solid") == "double":
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width * 2.35), stroke)
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width * 1.45), fill)
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width * 0.65), stroke)
    else:
        _composite_color_mask(layer, _expanded_mask(mask, stroke_width), stroke)


def _paint_bubble_fill(layer, mask, element):
    fill = _rgba(element.get("fill"), "#ffffff")
    body = Image.new("RGBA", layer.size, fill)
    if fill[3] < 255:
        body_alpha = mask.point(lambda value: int(value * fill[3] / 255))
        body.putalpha(body_alpha)
    else:
        body.putalpha(mask)
    layer.alpha_composite(body)


def _paint_bubble_decoration(layer, element, scale):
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


def _bubble_body_bounds(element, scale):
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    w = max(1.0, float(element.get("w", 1)) * scale)
    h = max(1.0, float(element.get("h", 1)) * scale)
    angle = math.radians(float(element.get("rotation", 0) or 0))
    cos_a, sin_a = abs(math.cos(angle)), abs(math.sin(angle))
    half_w = (w * cos_a + h * sin_a) / 2 + 2
    half_h = (w * sin_a + h * cos_a) / 2 + 2
    cx, cy = x + w / 2, y + h / 2
    return (cx - half_w, cy - half_h, cx + half_w, cy + half_h)


def _bubble_body_mask_small(element, scale, bounds, ratio):
    left, top, right, bottom = bounds
    width = max(1, int(math.ceil((right - left) * ratio)))
    height = max(1, int(math.ceil((bottom - top) * ratio)))
    x = float(element.get("x", 0)) * scale
    y = float(element.get("y", 0)) * scale
    w = max(1.0, float(element.get("w", 1)) * scale)
    h = max(1.0, float(element.get("h", 1)) * scale)
    mask = Image.new("L", (width, height), 0)
    _draw_bubble_body(_OffsetDraw(ImageDraw.Draw(mask), left, top, ratio), element, scale, x, y, w, h)
    rotation = float(element.get("rotation", 0) or 0)
    if rotation % 360:
        center = ((x + w / 2 - left) * ratio, (y + h / 2 - top) * ratio)
        mask = mask.rotate(-rotation, resample=Image.Resampling.BICUBIC, center=center, expand=False)
    binary = mask.point(lambda value: 255 if value >= 128 else 0)
    return {"image": binary, "bounds": bounds, "ratio": ratio, "area": binary.histogram()[255]}


def _masks_overlap(first, second):
    ratio = first["ratio"]
    first_left, first_top, first_right, first_bottom = first["bounds"]
    second_left, second_top, second_right, second_bottom = second["bounds"]
    left = max(first_left, second_left)
    top = max(first_top, second_top)
    right = min(first_right, second_right)
    bottom = min(first_bottom, second_bottom)
    if right <= left or bottom <= top:
        return False
    width = max(1, int(math.ceil((right - left) * ratio)))
    height = max(1, int(math.ceil((bottom - top) * ratio)))
    first_x = int(math.floor((left - first_left) * ratio))
    first_y = int(math.floor((top - first_top) * ratio))
    second_x = int(math.floor((left - second_left) * ratio))
    second_y = int(math.floor((top - second_top) * ratio))
    common = ImageChops.darker(
        first["image"].crop((first_x, first_y, first_x + width, first_y + height)),
        second["image"].crop((second_x, second_y, second_x + width, second_y + height)),
    )
    smaller = min(first["area"], second["area"])
    return smaller > 0 and common.histogram()[255] / smaller >= MERGE_MIN_OVERLAP_RATIO


def _bubble_merge_groups(elements, scale, mode):
    participants = [element for element in elements if _is_merge_participant(element)]
    if len(participants) < 2:
        return {}
    bounds = {id(element): _bubble_body_bounds(element, scale) for element in participants}
    biggest = max(max(box[2] - box[0], box[3] - box[1]) for box in bounds.values())
    ratio = min(1.0, MAX_BODY_MASK_SIDE / max(1.0, biggest))
    masks = {
        id(element): _bubble_body_mask_small(element, scale, bounds[id(element)], ratio)
        for element in participants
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
            if _bubble_panel_key(first, mode) != _bubble_panel_key(second, mode):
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
    for group in members.values():
        if len(group) < 2:
            continue
        head = group[0]
        for element in group:
            groups[id(element)] = {"parent": head, "is_first": element is head, "members": group}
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
    mask = _rotated_bubble_mask(layer.size, element, scale)
    if group["is_first"]:
        union = mask
        for member in group["members"]:
            if member is element:
                continue
            union = ImageChops.lighter(union, _rotated_bubble_mask(layer.size, member, scale))
        _paint_bubble_shadow(layer, union, parent, scale)
        _paint_bubble_outline(layer, union, parent, scale)
    _paint_bubble_fill(layer, mask, parent)
    if rotation % 360:
        decoration = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        _paint_bubble_decoration(decoration, element, scale)
        center = (
            (float(element.get("x", 0)) + float(element.get("w", 1)) / 2) * scale,
            (float(element.get("y", 0)) + float(element.get("h", 1)) / 2) * scale,
        )
        layer.alpha_composite(
            decoration.rotate(-rotation, resample=Image.Resampling.BICUBIC, center=center, expand=False)
        )
    else:
        _paint_bubble_decoration(layer, element, scale)
    _apply_element_opacity(layer, parent)
```

- [ ] **Step 4: Заменить тело `_draw_bubble`**

Тело `_draw_bubble` (от `def _draw_bubble(layer, element, scale):` до конца функции, сейчас строки 794–940) заменить на:

```python
def _draw_bubble(layer, element, scale):
    if str(element.get("shape") or "") == "dialogue" or element.get("dialogue_style"):
        _draw_dialogue_bubble(layer, element, scale)
        return
    mask, _body_mask = _bubble_shape_masks(layer.size, element, scale)
    _paint_bubble_shadow(layer, mask, element, scale)
    _paint_bubble_outline(layer, mask, element, scale)
    _paint_bubble_fill(layer, mask, element)
    _paint_bubble_decoration(layer, element, scale)
```

Старое поведение сохранено: маска тела, хвостов и точек строится теми же вызовами, порядок «тень → обводка → заливка → декор» тот же.

- [ ] **Step 5: Подключить группы в `_render_layer`**

В `_render_layer` после строки

```python
    pinned_frames = [
```

и её закрывающего `]` добавить:

```python
    merge_groups = _bubble_merge_groups(raw_elements, scale, _bubble_merge_mode(layout))
```

Затем заменить ветку баблов:

```python
        elif element.get("type") in ("bubble", "shape"):
            rotation = float(element.get("rotation", 0) or 0)
            if rotation % 360:
                bubble_layer = Image.new("RGBA", layer.size, (0, 0, 0, 0))
                _draw_bubble(bubble_layer, element, scale)
                _apply_element_opacity(bubble_layer, element)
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
            else:
                bubble_layer = Image.new("RGBA", layer.size, (0, 0, 0, 0))
                _draw_bubble(bubble_layer, element, scale)
                _apply_element_opacity(bubble_layer, element)
                layer.alpha_composite(bubble_layer)
```

на:

```python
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
```

- [ ] **Step 6: Запустить тесты**

Run: `python -m pytest tests/test_bubble_merge_renderer.py -q`

Expected: PASS — `8 passed`.

- [ ] **Step 7: Прогнать весь гейт**

Run: `$env:NODE_PATH = Join-Path $env:TEMP 'sbe-browser\node_modules'; python tools/validate_repo.py --browser`

Expected: код выхода 0; в сводке `"browser_passed": 6`, `"browser_skipped": 0` (все шесть `tests/*browser_smoke.cjs`; прежнее число 2 устарело).

- [ ] **Step 8: Коммит**

```bash
git add speech_bubble_forge/renderer.py tests/test_bubble_merge_renderer.py
git commit -m "Match Pillow exporter with bubble merge groups"
```

---

## Итоговая проверка

После всех задач выполнить:

```bash
$env:NODE_PATH = Join-Path $env:TEMP 'sbe-browser\node_modules'; python tools/validate_repo.py --browser
git status --short
```

Ожидается: гейт зелёный, в `git status` нет изменённых файлов, кроме чужих неотслеживаемых (`.idea/`, `MERGE_REQUEST.md`, `config/`, `tools/dev_server.py`).

## Решения человека по итогам финального ревью (2026-12-05)

1. Pillow: прозрачность родителя применяется на этапе покраски, а не масштабированием готового слоя участника. В слитой группе тело не-родителя больше не выходит плотнее тела родителя (в редакторе обе зоны дают одинаковую плотность); зона перекрытия по-прежнему смешивается дважды — это принятое ограничение спеки. Абсолютное расхождение «Canvas 192 против Pillow 127» для любого одиночного бабла предсуществующее и не закрывается.
2. Тесты на четыре случая добавляются в оба раннера (`tests/test_bubble_merge_renderer.py` и `tests/bubble_merge_browser_smoke.cjs`): цепочка из трёх и более баблов, стиль обводки `double`, хвосты и точки мысли в маске объединения, `opacity < 1` с одинаковой плотностью тела у всех участников.



