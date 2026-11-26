'use strict';
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const {fixture,compile}=require('./threads_run_next_fixture');
const P=require('./tuple-preparation');
const source=`abstraction ide.TupleCounter {
capabilities { SELF E }
tuples { Turn: U32 = 1; }
method Next() {
DREAD DR3, Turn
IADD DR4, DR3, #1
DWRITE DR4, Turn
RETURNAL #0
}
}`;
const candidate=compile(source);
const input=spawnSync('python3',['-c',`
import json,sys,hashlib,struct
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
for name in ["ide.TupleCounter","ide.TupleCounter.Other"]:
 local,plan=localize(words,d,name)
 plan.update(words=local,canonicalWords=words,codeSequence=0)
 result.append(plan)
d["target"]["slot"]=51
local,plan=localize(words,d,"ide.TupleCounter")
plan.update(words=local,canonicalWords=words,codeSequence=0)
result.append(plan)
json.dump(result,sys.stdout)
`],{input:JSON.stringify(candidate.words),encoding:'utf8'});
assert.equal(input.status,0,input.stderr);
const plans=JSON.parse(input.stdout);
const f=fixture([{controller:50,workers:[51,52]}]),sim=f.sim;
plans.forEach((p,i)=>{p.codeSlot=70+i;p.words[p.words.length-1]=f.gt(p.codeSlot,'E');});
const [first,second,peer]=plans;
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
const e=sim.readNSEntry(first.codeSlot),gt=f.gt(first.codeSlot,'E');
sim._installLumpHeaderContext(sim.parseGT(gt),first.codeSlot,e,sim.parseLumpHeader(first.words[0]),gt);
sim.pc=first.words[1]-1;
for(let i=0;i<3;i++) assert(sim.step());
assert.equal(sim.memory[address],2);
assert.deepEqual(sim.faultLog,[]);
assert.equal(P.prepare(sim,P.review(sim,first)).changedWords,0);
assert.equal(sim.memory[address],2,'repreparation must not reset runtime data');
P.prepare(sim,P.review(sim,second));
assert.equal(sim.memory[address+1],1);
assert.equal(sim.memory[address],2);
peer.codeSequence=7;
P.prepare(sim,P.review(sim,peer));
assert.equal(sim.readNSEntry(peer.codeSlot).gtSeq,7,'private code preserves its reserved generation');
const peerBase=f.instances[0].workers[0].base;
assert.equal(sim.memory[peerBase+f.layout.heapStart+4],1);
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
console.log('PASS native execution after explicit preparation, initialize-once, two instances, two Threads, stale/mismatched/untracked rejection');
