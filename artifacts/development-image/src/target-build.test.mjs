import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {build} from "esbuild";
const out = await build({entryPoints: [new URL("./target-build.ts", import.meta.url).pathname], bundle: true, format: "esm", write: false});
const t = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);

assert.equal(t.PLANNING_WORDS, 32768); assert.equal(t.PLANNING_BYTES, 131072);
let m = t.buildTarget();
const req = id => m.sized.find(r => r.id === id);
assert.equal(req("boot:table").words, 128);
assert.equal(req("boot:thread").words, 256);
assert.equal(req("app:table").words, null, "app table unknown, not saved64");
assert.equal(m.bound, false); assert.equal(m.buildReady, false);
// Exactly one shared PMM, first in common zone (after Namespace tables/Threads).
assert.equal(m.sized.filter(r => r.name === "ide.PhysicalMemoryManager").length, 1);
assert.deepEqual(m.regions.map(r => r.id), ["boot:table", "boot:thread", "app:table", "app:thread:Boot.Thread", "app:thread:Thread.2", "app:thread:Thread.3",
  "common:pmm", "boot:amoeba", "boot:sr", "app:amoeba", "app:sr"]);
assert.equal(req("common:pmm").shared, true);
assert.equal(req("boot:table").slot, 1); assert.equal(req("app:table").slot, 1);
assert.equal(req("boot:amoeba").slot, null); assert.equal(req("app:sr").slot, null);
// Local Amoeba/SR copies in both namespaces, resident.
for (const n of ["ide.Amoeba", "ide.SecurityRegulator"])
  assert.deepEqual(m.sized.filter(r => r.name === n).map(r => r.ns + r.residency), ["bootresident", "appresident"]);
// Required executables and hardware; obsolete excluded.
const names = m.sized.map(r => r.name);
for (const n of ["ide.consolidatedMint", "ide.Tunnel", "AppSystem"]) assert.ok(names.includes(n), n);
assert.equal(req("app:AppSystem").residency, "lazy"); assert.equal(req("app:AppSystem").words, null);
assert.equal(req("boot:artix7").residency, "external");
for (const h of ["UART", "LED", "button", "timer", "Ethernet", "HDMI", "SD", "M-control"]) assert.ok(req("boot:artix7").note.includes(h));
assert.ok(t.REVIEW.approvedTarget.hardwareMembers.includes("SD"));
assert.ok(req("boot:artix7").note.includes("0x300–0x33F"));
assert.ok(req("boot:artix7").note.includes("same Artix7 GT"));
assert.equal(m.sized.filter(r => r.id === "boot:artix7").length, 1);
assert.equal(req("boot:artix7").words, 0, "SD MMIO consumes no Namespace RAM");
assert.ok(!m.sized.some(r => r.name === "SD"), "SD is not a separate Namespace entry");
for (const o of t.OBSOLETE) assert.ok(!names.includes(o), o);
assert.ok(!names.some(n => /passkey/i.test(n)));
// Views never duplicate bodies; lazy never placed.
assert.ok(m.views.length === 6 && m.views.every(v => v.words === 0));
assert.equal(req("boot:recip").residency, "view"); assert.equal(req("app:recip").residency, "view");
assert.equal(m.support.length, 10); assert.ok(m.support.every(v => v.words === null && v.sizeSource === "unresolved"));
assert.ok(!m.regions.some(r => r.residency === "view" || r.residency === "lazy"));
// Known Boot prefix only; unknown App table blocks the rest; remainder never free.
assert.deepEqual(m.positioned.map(r => [r.id, r.start, r.words]), [["boot:table", 0, 128], ["boot:thread", 128, 256]]); assert.equal(m.freeWords, null);

// Evidence must be latest-verified-compilation with selected artifact identity.
const v = (name, w) => ({name, allocationWords: w, resolutionSource: "latest-verified-compilation", selection: {filename: name + ".lump", binaryHash: "ab" + w}});
const boot = [v("ide.PhysicalMemoryManager", 512), v("ide.Amoeba", 1024), v("Amoeba", 9),
  {name: "ide.SecurityRegulator", allocationWords: 768}];
m = t.buildTarget({boot});
const r2 = id => m.sized.find(r => r.id === id);
assert.equal(r2("common:pmm").words, 512); assert.equal(r2("boot:amoeba").words, 1024);
assert.equal(r2("boot:sr").words, null, "unverified row rejected");
for (const bad of [{...v("ide.SecurityRegulator", 5), resolutionSource: "saved"}, {...v("ide.SecurityRegulator", 5), selection: {filename: "x"}},
  {...v("ide.SecurityRegulator", 5), selection: {binaryHash: "x"}}, {...v("ide.SecurityRegulator", 5), unresolved: true}])
  assert.equal(t.buildTarget({boot: [bad]}).sized.find(r => r.id === "boot:sr").words, null);
assert.equal(t.buildTarget({boot: [v("ide.SecurityRegulator", 5)]}).sized.find(r => r.id === "boot:sr").words, 5);
assert.equal(m.positionedEnd, 384, "App table unknown blocks everything after Boot prefix");
assert.equal(m.regions.find(r => r.id === "common:pmm").start, null);
assert.equal(m.freeWords, null, "unknown B extent blocks free claim");
assert.equal(t.fraction(128), 128 / 32768); assert.equal(t.fraction(256) / t.fraction(128), 2);
// Conflicting PMM sizes stay unresolved.
m = t.buildTarget({boot, app: [v("ide.PhysicalMemoryManager", 600)]});
assert.equal(m.sized[0].words, null);

// Navigation: target is the Switch default; saved layout explicit with back path.
const app = readFileSync(new URL("./App.tsx", import.meta.url), "utf8");
assert.match(app, /onSwitch=\{key => \{ setReturnKey\(key\); setMode\("target"\)/);
assert.match(app, /onSavedLayout=\{\(\) => setMode\("saved"\)\}/);
assert.match(app, /Back to target build/);
assert.match(app, /<NextBitstreamDesign/);
console.log("target-build ok");
const hardware = t.buildTarget().external;
assert.equal(hardware.length, 1);
assert.equal(hardware[0].words, 0, "MMIO contributes zero RAM words");
assert(!t.buildTarget().regions.some(r => r.kind === "hardware"), "MMIO has no RAM placement");
