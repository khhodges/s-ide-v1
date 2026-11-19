import assert from "node:assert/strict";
import {build} from "esbuild";
import {createElement} from "react";
import {renderToStaticMarkup} from "react-dom/server";
const out = await build({
  stdin: {contents: 'export {default as Inventory} from "./NbPlanInventory"; export {planCoResidency} from "./nb-plan";',
    resolveDir: new URL(".", import.meta.url).pathname, loader: "tsx"},
  bundle: true, format: "cjs", platform: "node", external: ["react", "react/jsx-runtime"],
  jsx: "automatic", write: false,
});
import {createRequire} from "node:module";
const module = {exports: {}};
new Function("require", "module", "exports", out.outputFiles[0].text)(createRequire(import.meta.url), module, module.exports);
const {Inventory, planCoResidency} = module.exports;
const rows = [
  {slot: 1, kind: "namespace", binaryStatus: "not-applicable", binaryReason: "No separate saved binary."},
  {slot: 2, kind: "thread", geometry: {sizeWords: 64}, binaryStatus: "resolved"},
  {slot: 3, kind: "lump", binaryStatus: "unresolved", binaryReason: "Exact binary is missing."},
  {slot: 4, kind: "mmio", binaryStatus: "not-applicable"},
].map(r => ({name: r.kind, location: 0, allocationWords: 256, ...r}));
const plan = planCoResidency([{side: "A", layoutSource: "saved-design-layout", rows}], null);
assert.equal(plan.items.find(i => i.slot === 2).binaryWords, 64);
const html = renderToStaticMarkup(createElement(Inventory, {items: [...plan.items, ...plan.external], onSelect() {}}));
assert.equal((html.match(/Not applicable/g) || []).length, 2);
assert.match(html, /Unresolved/);
assert.match(html, /Exact binary is missing/);
assert.match(html, /<td>64<\/td>/);
assert.doesNotMatch(html, /Unknown/);
console.log("Binary inventory labels and exact sizes passed");
