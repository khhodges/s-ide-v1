import assert from "node:assert/strict";
import {build} from "esbuild";

const out = await build({
  entryPoints: [new URL("./target-build.ts", import.meta.url).pathname],
  bundle: true, format: "esm", write: false,
});
const target = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);
const model = target.buildTarget();
const hardware = model.sized.filter(row => row.id === "boot:artix7");

assert.ok(target.REVIEW.approvedTarget.hardwareMembers.includes("SD"));
assert.equal(hardware.length, 1);
assert.equal(hardware[0].residency, "external");
assert.equal(hardware[0].words, 0, "SD MMIO consumes no Namespace RAM");
assert.ok(hardware[0].note.includes("0x300–0x33F"));
assert.ok(hardware[0].note.includes("same Artix7 GT"));
assert.ok(!model.sized.some(row => row.name === "SD"), "SD must not create a separate GT entry");
assert.ok(!model.regions.some(row => row.id === "boot:artix7"), "MMIO is not resident RAM");
console.log("Artix7 SD grouping checks passed");
