'use strict';
const assert=require('node:assert/strict');
const {fixture}=require('./amoeba_named_fixture');
const {verifyFixture,verifyMethod}=require('../scripts/amoeba_named_rtc');
const {bindings,resolveName}=require('../scripts/amoeba_named_contract');
const {build}=require('../scripts/build_amoeba_named');
{
    const b=bindings([{thread:'ide.ThreadC',instances:['Other','Work','Another']}]);
    assert.equal(resolveName(b,'ide.ThreadC','Work'),1);
    assert.throws(()=>resolveName(b,'ide.ThreadC','Missing'),/Undeclared/);
    assert.throws(()=>bindings([{thread:'ide.ThreadC',instances:['Work','Work']}]),/duplicate/);
    assert.equal(build(b.contexts).binding.entries.length,3);
}
{
    const f=fixture(),proof=verifyFixture(f);
    for(let thread=0;thread<3;thread++)for(const method of [0,1,2,3]){
        const r=f.run(thread,method);
        assert.equal(r.fault,null);
        assert(r.trace.length<proof.maxSteps+4);
        assert(r.trace.every(t=> ![4,5,7,8,9].includes(t.raw>>>27)),
            'no Thread switch, Lambda, fused operation or yield in local transaction');
        assert(!f.sim.output.includes('[Timer]'));
    }
    f.sim.irqState.timerArmed=true;
    assert.throws(()=>verifyFixture(f),/timer/);
    f.sim.irqState.timerArmed=false;
    f.sim.abstractionRegistry={};
    assert.throws(()=>verifyFixture(f),/callbacks/);
    f.sim.abstractionRegistry=null;
    f.sim.nsHandlers[f.slots.amoeba]=()=>({ok:true});
    assert.throws(()=>verifyFixture(f),/Namespace host handlers/);
    delete f.sim.nsHandlers[f.slots.amoeba];
    f.sim.nsHandlers[f.slots.queue]=()=>({ok:true});
    assert.throws(()=>verifyFixture(f),/Namespace host handlers/);
    delete f.sim.nsHandlers[f.slots.queue];
    f.sim.awaitingLump={slot:f.slots.payload};
    assert.throws(()=>verifyFixture(f),/pending external fetch/);
    f.sim.awaitingLump=null;
    f.sim.memory[f.bases.queue+3]^=1;
    assert.throws(()=>verifyFixture(f),/bytes mismatch/);
}
{
    const {compileSource}=require('../scripts/build_amoeba_flag');
    for(const text of ['CHANGE CR2','SWITCH CR1, #1','BRANCH #0','CALL CR1, #0']){
        const a=compileSource(`abstraction test.Bad {
method Run() {
${text}
RETURNAL #0
}
}`);
        assert.throws(()=>verifyMethod(a.compiled.methods[0].code,{calls:true}),/RTC/);
    }
}
{
    // Application has only Queue E, not Amoeba E or any instance-storage view.
    const f=fixture();
    const r=f.run(0,0,{driverSource:`abstraction test.Unauthorized {
capabilities { SELF E, ide.Queue E }
method Run() {
 LOAD CR8, CR6, #2
 DWRITE DR3, CR8, #1
 HALT
}
}`});
    assert(r.fault,'out-of-scope C-list access faults before storage mutation');
    assert.equal(f.sim.memory[f.stores[0].base+1],0);
    assert.equal(f.sim.memory[f.stores[0].base+6],0);
}
{
    const f=fixture();
    f.sim.memory[f.bases.queue+f.artifacts.queue.words.length-1]=f.gt(f.slots.amoeba,'L');
    assert.throws(()=>verifyFixture(f),/exact native Amoeba/);
    const r=f.run(0,0,{message:91});
    assert(r.fault,'native CALL rejects function without E authority');
    assert.equal(f.sim.memory[f.stores[0].base+1],0);
    assert.equal(f.sim.memory[f.stores[0].base+6],0);
}
console.log('PASS RTC exact-byte forward call graph, runtime bound, rejected timers/yields/mutation, compile-time names, application authority');
