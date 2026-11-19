import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {build} from "esbuild";
const out = await build({entryPoints: [new URL("./nb-plan.ts", import.meta.url).pathname], bundle: true, format: "esm", write: false});
const p = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);
const g = await import(`data:text/javascript;base64,${Buffer.from((await build({entryPoints: [new URL("./nb-geometry.ts", import.meta.url).pathname], bundle: true, format: "esm", write: false})).outputFiles[0].text).toString("base64")}`);
const ns = {slot: 0, name: "Boot.NS", kind: "namespace", location: 0, allocationWords: 64};
const th = {slot: 1, name: "Boot.Thread", kind: "thread", location: 64, allocationWords: 128};
const lump = (slot, words, extra = {}) => ({slot, name: "L" + slot, kind: "lump", location: 192, allocationWords: words, filename: "s.lump", lump_version: 1, ...extra});
const io = {slot: 9, name: "LED_DEV", kind: "mmio", location: 0x40000000, allocationWords: 4};
const rowsA = [ns, th, lump(2, 64), io], rowsB = [ns, th, lump(2, 64), lump(3, 128)];
const frozen = JSON.stringify([rowsA, rowsB]);
const design = side => ({side, rows: side === "A" ? rowsA : rowsB, layoutSource: "saved-design-layout"});
// Same saved addresses in A and B, same identity: still separate, disjoint copies.
let plan = p.planCoResidency([design("B"), design("A")], null);
assert.equal(p.overlaps(plan.items), false, "no overlap within/across A and B");
assert.equal(plan.items.length, 7);
assert.deepEqual(plan.items.map(i => i.side + i.kind[0] + i.start), ["An0", "At64", "Al192", "Bn256", "Bt320", "Bl448", "Bl512"]);
assert.equal(plan.items.filter(i => i.kind === "lump" && i.slot === 2).length, 2, "duplicate identity copies kept");
assert.equal(plan.requiredWords, 640); assert.equal(plan.status, "required-only");
assert.deepEqual(plan.zoneWords, {namespaceA: 256, namespaceB: 384, lumpZone: 0});
assert.equal(plan.external.length, 1, "MMIO listed externally");
assert.equal(plan.items.find(i => i.side === "A" && i.kind === "thread").sourceStart, 64, "source address kept");
assert.equal(JSON.stringify([rowsA, rowsB]), frozen, "saved inputs not mutated");
// Capacity.
assert.equal(p.planCoResidency([design("A"), design("B")], 640).status, "fits");
assert.equal(p.planCoResidency([design("A"), design("B")], 639).status, "insufficient");
// Proportional exact sizes: 64 vs 128 word LUMPs -> 1:2.
const b2 = plan.items.find(i => i.side === "B" && i.slot === 2), b3 = plan.items.find(i => i.side === "B" && i.slot === 3);
assert.equal(g.extentToY(b3.start, b3.words, 640, 0, 420).h / g.extentToY(b2.start, b2.words, 640, 0, 420).h, 2);
// Unknown sizes stay inspectable but do not block the known allocation layout.
plan = p.planCoResidency([{side: "A", rows: [ns, lump(2, null), lump(3, 64)], layoutSource: "saved-design-layout"}], 10000);
assert.equal(plan.status, "fits"); assert.equal(plan.requiredWords, 128);
assert.equal(plan.items.find(i => i.slot === 3).start, 64, "known entry placed after unknown");
assert.equal(plan.items.find(i => i.slot === 2).words, null);
assert.deepEqual(plan.zoneWords, {namespaceA:128, namespaceB:0, lumpZone:0});
// Lazy LUMP without allocation: not provisioned, not unresolved.
plan = p.planCoResidency([{side: "A", rows: [ns, lump(4, 0, {policy: "Lazy"})], layoutSource: "saved-design-layout"}], null);
assert.equal(plan.notProvisioned.length, 1); assert.equal(plan.status, "required-only");
// Namespace authority range (non design layout) is not a table extent.
plan = p.planCoResidency([{side: "A", rows: [{...ns, allocationWords: 16384}], layoutSource: "saved-locations"}], null);
assert.equal(plan.status, "required-only"); assert.equal(plan.items[0].words, null);
// Overflow.
plan = p.planCoResidency([{side: "A", rows: [lump(1, 0x80000000), lump(2, 0x80000000), lump(3, 1)], layoutSource: "saved-design-layout"}], null);
assert.equal(plan.status, "overflow");
assert.equal(p.planCoResidency([], 100).status, "empty");
// A peer reference occupies its existing table slot, not a second table body.
plan = p.planCoResidency([
  {side:"A", layoutSource:"saved-design-layout", rows:[
    {...ns, allocationWords:256}, {...th, allocationWords:256},
    {...th, slot:13, allocationWords:256},
    {slot:12, name:"B", kind:"namespace-reference", unresolved:true},
    lump(4,512), lump(8,1024)]},
  {side:"B", layoutSource:"saved-design-layout", rows:[
    {...ns, allocationWords:256}, {...th, allocationWords:256},
    {...th,slot:11,allocationWords:256}, {...th,slot:12,allocationWords:256},
    lump(22,512), lump(23,1024), lump(24,null,{policy:"Lazy",unresolved:true,resolutionError:"Not implemented"})]}
], 32768);
assert.deepEqual(plan.zoneWords,{namespaceA:2304,namespaceB:2560,lumpZone:0});
assert.equal(plan.requiredWords,4864);
assert.equal(plan.items.filter(i=>i.start!==null).length,11);
assert.equal(plan.status,"fits");
assert.equal(plan.notProvisioned[0].problem,"Not implemented");
assert.equal(p.overlaps(plan.items),false);
// LL runtime reservations follow both complete startup Namespace zones.
const lazyInputs = [
  {side:"A",layoutSource:"saved-design-layout",rows:[ns,th,lump(2,64),lump(3,0,{policy:"Lazy",plannedWords:512,geometry:{sizeWords:2048}})]},
  {side:"B",layoutSource:"saved-design-layout",rows:[ns,th,lump(2,128),lump(3,0,{policy:"Lazy",plannedWords:256}),lump(4,null,{policy:"Lazy",unresolved:true,resolutionError:"Unfinished"})]},
];
const before = JSON.stringify(lazyInputs);
plan = p.planCoResidency(lazyInputs, null);
assert.deepEqual(plan.zoneWords,{namespaceA:256,namespaceB:320,lumpZone:768});
assert.equal(plan.requiredWords,1344);
assert.equal(plan.knownResidentWords,576);
assert.equal(plan.lazyWords,768);
assert.equal(plan.lazyUnresolved,1);
assert.deepEqual(plan.items.filter(i=>i.lazy).map(i=>[i.start,i.words]),[[576,512],[1088,256],[null,null]]);
assert.equal(new Set(plan.items.map(i=>`${i.side}:${i.slot}`)).size,plan.items.length);
assert.equal(p.overlaps(plan.items),false);
assert.equal(p.planCoResidency(lazyInputs,1343).status,"insufficient");
assert.equal(JSON.stringify(lazyInputs),before);
console.log("PASS co-resident plan: disjoint, separate copies, capacity, unresolved, overflow, immutable inputs");
