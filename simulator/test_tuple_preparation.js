'use strict';
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const {fixture,compile}=require('./threads_run_next_fixture');
const P=require('./tuple-preparation');
const fs=require('node:fs'),vm=require('node:vm');
const source=`abstraction ide.TupleCounter {
capabilities { SELF E }
tuples { Turn: U32 = 1; Signed: I32 = -1; }
method Next() {
DREAD DR3, Turn
IADD DR4, DR3, #1
DWRITE DR4, Turn
RETURNAL #0
}
}`;
const candidate=compile(source);
const input=spawnSync('python3',['-c',`
import json,sys,hashlib,struct,copy
from server.named_tuples import reserve,localize
from server.thread_initial_design import validate_design
words=json.load(sys.stdin)
digest=hashlib.sha256(struct.pack(f">{len(words)}I",*words)).hexdigest()
d=validate_design(dict(sizeWords=512,stackWords=64,
 target=dict(slot=50,sequence=0,namespaceSequence=0,name="Controller",namespaceName="Boot.NS"),
 tuples=[dict(name="Markers",offset=0,policy="initialize",fields=[
 dict(name="v",type="words",size=4,initial=0)])],
 initialization=dict(dataRegisters=[None]*16,capabilityRegisters=[None]*12)))
d=reserve(d,"ide.TupleCounter","counter.lump",words,digest)
d=reserve(d,"ide.TupleCounter.Other","counter.lump",words,digest)
result=[]
designs=[]
for name in ["ide.TupleCounter","ide.TupleCounter.Other"]:
 local,plan=localize(words,d,name)
 plan.update(words=local,canonicalWords=words,codeSequence=0)
 result.append(plan)
 designs.append(copy.deepcopy(d))
d["target"]["slot"]=51
local,plan=localize(words,d,"ide.TupleCounter")
plan.update(words=local,canonicalWords=words,codeSequence=0)
result.append(plan)
designs.append(d)
json.dump(dict(plans=result,designs=designs),sys.stdout)
`],{input:JSON.stringify(candidate.words),encoding:'utf8'});
assert.equal(input.status,0,input.stderr);
const {plans,designs}=JSON.parse(input.stdout);
const f=fixture([{controller:50,workers:[51,52]}]),sim=f.sim;
plans.forEach((p,i)=>{p.codeSlot=70+i;p.words[p.words.length-1]=f.gt(p.codeSlot,'E');});
const [first,second,peer]=plans;
assert.equal(P.lookup(sim,designs[0],first.instance).available,false);
let display='',renders=0;
const ui=vm.createContext({sim,TuplePreparation:P,
    fetch:()=>{throw new Error('Inspection must never request preparation or server writes');}});
vm.runInContext(fs.readFileSync(__dirname+'/app-tuple-instances.js','utf8'),ui);
const hooks={snapshot:()=>designs[0],render:()=>{renders++;
    display=ui.TupleInstanceUI.render(designs[0].tupleInstances,hooks);}};
hooks.render();
assert.match(display,/Declared initial value/);
assert.match(display,/Unavailable/);
const beforeLoad=sim.memory.slice();
assert.equal(sim.loadLumpBinary(candidate.words,72,{activateExecution:true}),false);
assert.match(sim.lastLumpLoadError,/tuples are unresolved/);
assert.deepEqual(sim.memory,beforeLoad,'ordinary loading cannot activate an unbound tuple program');
const review=P.review(sim,first);
const prepared=P.prepare(sim,review);
assert.equal(prepared.initialized,true);
assert.equal(sim.readNSEntry(first.codeSlot).word3_cache_token,prepared.entryGT,
    'private executable descriptor retains its bound SELF identity');
const address=f.instances[0].controller.base+f.layout.heapStart+4;
assert.equal(sim.memory[address],1);
let observed=P.lookup(sim,designs[0],first.instance);
assert.equal(observed.available,true,observed.reason);
assert.equal(observed.fields[0].current,1);
assert.equal(observed.fields[0].initial,1);
assert.equal(observed.fields[0].name,'ide.TupleCounter.Turn.value');
assert.equal(observed.fields[0].address,address);
assert.equal(observed.fields[0].rangeStart,4);
assert.equal(observed.thread.name,'Controller');
assert.equal(observed.fields[1].initial,-1);
assert.equal(observed.fields[1].current,-1,'signed current values use the declared field type');
// Lookup is insensitive to JSON object key ordering across Python/JS.
const reorder=value=>JSON.parse(JSON.stringify(value,(_key,v)=>v && !Array.isArray(v) &&
    typeof v==='object' ? Object.fromEntries(Object.entries(v).reverse()) : v));
assert.equal(P.lookup(sim,reorder(designs[0]),first.instance).available,true);
const e=sim.readNSEntry(first.codeSlot),gt=f.gt(first.codeSlot,'E');
sim._installLumpHeaderContext(sim.parseGT(gt),first.codeSlot,e,sim.parseLumpHeader(first.words[0]),gt);
sim.pc=first.words[1]-1;
for(let i=0;i<3;i++) assert(sim.step());
assert.equal(sim.memory[address],2);
const afterNative=sim.memory.slice();
for(let n=0;n<5;n++) {
    observed=P.lookup(sim,designs[0],first.instance);
    assert.equal(observed.fields[0].current,2);
    assert.equal(observed.fields[0].initial,1);
    ui.TupleInstanceUI.inspect();
    assert.match(display,/ide.TupleCounter.Turn.value/);
    assert.match(display,/Boot.NS \/ Controller/);
    assert.match(display,/<td>4\.\.4<\/td><td>1<\/td><td>2<\/td>/);
}
assert.equal(renders,6);
assert.deepEqual(sim.memory,afterNative,'repeated runtime inspection and rendering leave all memory untouched');
observed.fields[0].initial=999;
observed.thread.name='Changed';
assert.equal(P.lookup(sim,designs[0],first.instance).fields[0].initial,1,'lookup returns detached metadata');
for(const mutate of [
    d=>d.target.sequence++,
    d=>d.target.namespaceSequence++,
    d=>d.target.name='Other',
    d=>d.sizeWords*=2,
    d=>d.stackWords*=2,
    d=>d.tuples[1].offset++,
    d=>d.tuples[1].fields[0].initial=8,
    d=>d.tupleInstances[0].binary_hash='stale',
    d=>d.tupleInstances[0].requirements[0].fields[0].name='changed',
]) {
    const changed=structuredClone(designs[0]);mutate(changed);
    assert.equal(P.lookup(sim,changed,first.instance).available,false);
}
const codeWord=sim.memory[e.word0_location+2];
sim.memory[e.word0_location+2]^=1;
assert.equal(P.lookup(sim,designs[0],first.instance).available,false);
sim.memory[e.word0_location+2]=codeWord;
const header=sim.memory[f.instances[0].controller.base];
sim.memory[f.instances[0].controller.base]^=1<<10;
assert.equal(P.lookup(sim,designs[0],first.instance).available,false);
sim.memory[f.instances[0].controller.base]=header;
sim.memory[address]=0;
assert.equal(P.lookup(sim,designs[0],first.instance).fields[0].current,0);
ui.TupleInstanceUI.inspect();
assert.match(display,/<td>1<\/td><td>0<\/td>/,'verified zero must not display as unavailable or initial value');
sim.memory[address]=2;
const originalMemory=sim.memory;
sim.memory=originalMemory.slice();
assert.equal(P.lookup(sim,designs[0],first.instance).available,false);
sim.memory=originalMemory;
const epoch=sim._tuplePreparationEpoch;
sim._tuplePreparationEpoch=(epoch||0)+1;
assert.equal(P.lookup(sim,designs[0],first.instance).available,false);
ui.TupleInstanceUI.inspect();
assert.doesNotMatch(display,/<td>1<\/td><td>2<\/td>/,'stale values are not retained in the display');
sim._tuplePreparationEpoch=epoch;
assert.deepEqual(sim.faultLog,[]);
assert.equal(P.prepare(sim,P.review(sim,first)).changedWords,0);
assert.equal(sim.memory[address],2,'repreparation must not reset runtime data');
P.prepare(sim,P.review(sim,second));
assert.equal(sim.memory[address+2],1);
assert.equal(sim.memory[address],2);
peer.codeSequence=7;
P.prepare(sim,P.review(sim,peer));
assert.equal(sim.readNSEntry(peer.codeSlot).gtSeq,7,'private code preserves its reserved generation');
const peerBase=f.instances[0].workers[0].base;
assert.equal(sim.memory[peerBase+f.layout.heapStart+4],1);
assert.equal(P.lookup(sim,designs[1],second.instance).fields[0].current,1);
assert.equal(P.lookup(sim,designs[2],peer.instance).thread.slot,51);
assert.equal(P.lookup(sim,designs[2],peer.instance).fields[0].current,1);
assert.equal(sim.memory[address],2);
for (const mutate of [
 p=>p.bindingHash='different',
 p=>p.target.sequence=1,
 p=>p.sizeWords=1024,
 p=>p.stackWords=32,
 p=>p.codeSlot=74,
]) {
    const p=JSON.parse(JSON.stringify(first));mutate(p);
    assert.throws(()=>P.review(sim,p));
    assert.equal(sim.memory[address],2);
}
const untracked=JSON.parse(JSON.stringify(peer));
untracked.target.slot=52;untracked.codeSlot=76;
const unknownAddress=f.instances[0].workers[1].base+f.layout.heapStart+4;
sim.memory[unknownAddress]=7;
assert.throws(()=>P.review(sim,untracked),/untracked runtime data/);
sim.running=true;
assert.throws(()=>P.review(sim,first),/Stop Run or Walk/);
sim.running=false;
const idleMemory=sim.memory.slice();
const finalReview=P.review(sim,first);
global._canPrepareSavedArtifactWhileIdle=()=>false;
assert.throws(()=>P.review(sim,first),/Stop Run or Walk/);
assert.throws(()=>P.prepare(sim,finalReview),/Stop Run or Walk/);
delete global._canPrepareSavedArtifactWhileIdle;
for(const flag of ['_simRunActive','walkRunning','bootAnimating','_idx1AdmissionInFlight']) {
    global[flag]=true;
    assert.throws(()=>P.review(sim,first),/Stop Run or Walk/);
    assert.throws(()=>P.prepare(sim,finalReview),/Stop Run or Walk/);
    delete global[flag];
}
for(const service of ['SimulationPreparation','DesignSimulation']) {
    global[service]={isBusy:()=>true};
    assert.throws(()=>P.review(sim,first),/boot\/preparation/);
    delete global[service];
}
sim._bootPrefetchPromise=Promise.resolve();
assert.throws(()=>P.review(sim,first),/boot\/preparation/);
sim._bootPrefetchPromise=null;
const resolves=sim._pendingResolves;
sim._pendingResolves=new Map([['pending',{}]]);
assert.throws(()=>P.review(sim,first),/boot\/preparation/);
sim._pendingResolves=resolves;
sim.awaitingLump={};
assert.throws(()=>P.review(sim,first),/boot\/preparation/);
sim.awaitingLump=null;
assert.deepEqual(sim.memory,idleMemory,'control-plane activity never permits preparation writes');
const pending=JSON.parse(JSON.stringify(peer));
pending.target.slot=52;pending.codeSlot=76;
sim.memory[unknownAddress]=0;
const stale=P.review(sim,pending);sim.memory[unknownAddress]=9;
assert.throws(()=>P.prepare(sim,stale),/untracked runtime data|changed during review/);
assert.equal(sim.readNSEntry(76),null);
assert.equal(sim.memory[unknownAddress],9);
console.log('PASS native execution, read-only named inspection/UI refresh, zero vs unavailable, initialize-once, two instances, two Threads, stale/mismatched/untracked rejection');
