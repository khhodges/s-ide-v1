import assert from "node:assert/strict";
const src = (await import("node:fs")).readFileSync(new URL("./image-api.ts", import.meta.url), "utf8");
const body = src.match(/export function sendAllowed[^{]*\{([\s\S]*?)\n\}/)[1];
const sendAllowed = new Function("input", body);
assert.equal(sendAllowed(null), false);
assert.equal(sendAllowed({inspectionOnly: true, releaseApproved: false}), false);
assert.equal(sendAllowed({inspectionOnly: true}), false);
assert.equal(sendAllowed({releaseApproved: false}), false);
assert.equal(sendAllowed({}), true);
const selectedBody = src.match(/export function requireSelectedBuild[^{]*\{([\s\S]*?)\n\}/)[1];
const requireSelectedBuild = new Function("image", selectedBody);
assert.throws(() => requireSelectedBuild({preparation_only:true, transfer_blocker:"Pair cannot load"}),
  /Pair cannot load/);
assert.doesNotThrow(() => requireSelectedBuild({namespace_revision_id:"design:exact",
  freshness_policy:"selected-saved-binaries"}));
assert.throws(() => requireSelectedBuild({namespace_revision_id:"design:exact",
  freshness_policy:"latest-every-lump"}), /exact saved LUMPs/);
const page = (await import("node:fs")).readFileSync(new URL("./DevelopmentImage.tsx", import.meta.url), "utf8");
const linkedExpression = page.match(/const linked = ([\s\S]*?);\n        const choice/)[1];
const selectLinked = new Function("selectionRefresh", "location", "NamespaceSelection",
  "return " + linkedExpression);
const remembered = {current:()=>"namespace:ascending", read:()=>"namespace:phase1"};
assert.equal(selectLinked(0, {search:"?namespace=design%3Aexact-pair"}, remembered), "design:exact-pair");
assert.equal(selectLinked(1, {search:"?namespace=design%3Aexact-pair"}, remembered), "namespace:ascending");
console.log("send-allowed ok");
