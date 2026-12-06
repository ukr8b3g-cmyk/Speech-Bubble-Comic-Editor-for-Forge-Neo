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
