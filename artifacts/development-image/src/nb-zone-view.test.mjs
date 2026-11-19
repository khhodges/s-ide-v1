import assert from "node:assert/strict";
import {build} from "esbuild";
const out = await build({entryPoints:[new URL("./nb-zone-view.ts",import.meta.url).pathname],bundle:true,format:"esm",write:false});
const {zoneGlassItems} = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);
const items=[
  {side:"A",slot:1,name:"A table",zone:"namespaceA",kind:"namespace",words:256,start:0},
  {side:"A",slot:2,name:"Thread",zone:"namespaceA",kind:"thread",words:512,start:256},
  {side:"B",slot:1,name:"B",zone:"namespaceB",kind:"namespace",words:1024,start:768},
  {side:"A",slot:4,name:"Lump",zone:"lumpZone",kind:"lump",words:1536,start:1792},
  {side:"B",slot:4,name:"Lump",zone:"lumpZone",kind:"lump",words:1536,start:3328},
  {side:"A",slot:12,name:"Peer",zone:"namespaceA",words:null,start:null},
];
const frozen=JSON.stringify(items);
const overview=zoneGlassItems(items,null);
assert.deepEqual(overview.map(x=>[x.zone,x.start,x.words]),[
  ["namespaceA",0,768],["namespaceB",768,1024],["lumpZone",1792,3072]]);
for(const zone of ["namespaceA","namespaceB","lumpZone"]){
  const view=zoneGlassItems(items,zone);
  assert.deepEqual(view.filter(x=>x.zone===zone),items.filter(x=>x.zone===zone&&x.start!==null));
  assert.equal(view.reduce((n,x)=>n+x.words,0),4864);
  assert.equal(view.filter(x=>x.kind==="zone").length,2);
}
assert.deepEqual(zoneGlassItems([],null),[]);
const named = zoneGlassItems(items, null, {A:"Boot.Services", B:"AliceMallory.Application"});
assert.deepEqual(named.map(i=>i.name),["Boot.Services","AliceMallory.Application","Resident LUMPs"]);
assert.deepEqual(named.map(i=>[i.start,i.words]),[[0,768],[768,1024],[1792,3072]]);
assert.equal(JSON.stringify(items),frozen);
console.log("PASS zone overview, member expansion, build ordering, totals, immutable inputs");
