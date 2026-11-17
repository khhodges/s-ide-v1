import assert from "node:assert/strict";
import {build} from "esbuild";
const result = await build({
  stdin: {contents: `
    import {createElement} from "react";
    import {renderToStaticMarkup} from "react-dom/server";
    import Glass from "./NbPlanGlass";
    export const render = props => renderToStaticMarkup(createElement("svg", null, createElement(Glass, props)));
  `, resolveDir: new URL(".", import.meta.url).pathname},
  bundle: true, platform: "node", format: "esm", write: false, jsx: "automatic",
});
// React's server bundle uses Node requires.
const {createRequire} = await import("node:module");
globalThis.__glassTestRequire = createRequire(import.meta.url);
const code = `const require = globalThis.__glassTestRequire;\n${result.outputFiles[0].text}`;
const {render} = await import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`);
const items = [1, 64, 128].map((words, slot) => ({
  side: "A", slot, name: `Object${slot}`, kind: "lump", start: slot * 128, words,
}));
const svg = render({items, scaleWords: 32768, top: 42, height: 420,
  capacityWords: null, freeStart: 384, pick: null, related: () => false,
  colorFor: () => "#73d7c0", onSelect: () => {}});
const heights = [...svg.matchAll(/<rect[^>]*height="([^"]+)"/g)].map(m => Number(m[1]));
assert.equal(heights[1], 420 / 32768, "one-word allocation is not inflated");
assert.equal(heights[3] / heights[2], 2, "128 words has twice the height of 64 words");
assert.equal(heights[0], (32768 - 384) / 32768 * 420, "unallocated space uses the same scale");
assert(svg.includes("256 bytes"), "exact byte size is inspectable");
assert(svg.includes("unallocated words"), "unallocated capacity is explicit");
console.log("PASS rendered Glass uses exact memory proportions, including subpixel allocations and unallocated space");
