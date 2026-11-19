import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("switching to two-Namespace design exposes both selectors, not the fixed target", () => {
  const app = readFileSync(new URL("./App.tsx", import.meta.url), "utf8");
  assert.match(app, /<DevelopmentImage onSwitch=\{key => \{ setReturnKey\(key\); setMode\("saved"\); \}\}/);
  assert.match(app, /Fixed target preview/);
  assert.match(app, /<NextBitstreamDesign returnKey=\{returnKey\} hidden=\{mode !== "saved"\}/);
  const design = readFileSync(new URL("./NextBitstreamDesign.tsx", import.meta.url), "utf8");
  assert.match(design, /<NamespacePicker id="nb-ref-a"/);
  assert.match(design, /<NamespacePicker id="nb-ref-b"/);
});

test("stacked planning panels do not size themselves from the auto-growing iframe viewport", () => {
  const app = readFileSync(new URL("./App.tsx", import.meta.url), "utf8");
  const design = readFileSync(new URL("./NextBitstreamDesign.tsx", import.meta.url), "utf8");
  assert.match(app, /<div className="kiss-workbench" style=\{\{minHeight: 0\}\}>/);
  assert.match(design, /<main className="kiss-workbench" style=\{\{minHeight: 0\}\}/);
});
