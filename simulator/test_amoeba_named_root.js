'use strict';
const assert=require('node:assert/strict');
const {fixture}=require('./amoeba_named_fixture');
const {demonstration}=require('../scripts/build_amoeba_named');
const {compileSource}=require('../scripts/build_amoeba_flag');
for(let thread=0;thread<3;thread++){
    const f=fixture(),app=demonstration(f.artifacts.binding),
        supervisor=compileSource(`abstraction test.Supervisor {
capabilities { SELF E }
method Run() {
 HALT
}
}`);
    const appSlot=48,supervisorSlot=49,appBase=49152,supervisorBase=57344;
    f.install(appSlot,appBase,app.words);
    f.sim.memory.set([f.gt(appSlot,'E'),f.gt(f.slots.queue,'E')],
        appBase+app.words.length-app.cc);
    f.install(supervisorSlot,supervisorBase,supervisor.words);
    f.sim.memory[supervisorBase+supervisor.words.length-supervisor.cc]=f.gt(supervisorSlot,'E');
    for(const root of f.artifacts.binding.roots)
        f.sim.memory[f.amoebaCaps+root.entryRow]=f.gt(appSlot,'E');
    f.sim.memory[f.amoebaCaps+f.artifacts.binding.supervisorRow]=f.gt(f.slots.stranger);
    const root=f.layout.stackEnd-2,sto=root-2,base=f.bases.stranger;
    f.sim.memory[base+root+1]=f.gt(supervisorSlot,'E');
    f.sim.memory[base+root+2]=f.sim._packFrameWordRaw(0x7fff,1,f.layout.stackEnd);
    f.sim.memory[base+sto+1]=f.gt(supervisorSlot,'E');
    f.sim.memory[base+sto+2]=f.sim._packFrameWordRaw(supervisor.words[1]-1,1,root);
    f.sim.memory[base+f.layout.protectedStoOffset]=f.sim._packProtectedIndicator(sto,1,{},0);
    f.sim.memory[base+f.layout.capsStart]=f.gt(supervisorSlot,'E');
    const r=f.run(thread,2,{target:'amoeba'});
    assert.equal(r.fault,null,JSON.stringify(r.fault));
    assert.equal(f.sim._currentThreadSlot,f.slots.stranger);
    assert(r.trace.some(t=>t.slot===appSlot));
    assert(r.trace.some(t=>t.slot===supervisorSlot));
    const switches=r.trace.filter(t=>(t.raw>>>27)===4);
    assert.equal(switches.length,1,'only root switches after application returns');
    for(const store of f.stores) {
        assert.equal(f.sim.memory[store.base+6],store.thread===thread?1:0);
        if(store.thread===thread)assert.equal(f.sim.memory[store.base+7],100+store.selector);
    }
}
console.log('PASS native Start -> shared application -> Queue -> Amoeba -> RETURN -> supervisor CHANGE, three contexts');
