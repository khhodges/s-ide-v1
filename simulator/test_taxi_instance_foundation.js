'use strict';
// Provision once, then execute native instructions only. Observation is read-only.
const assert = require('node:assert/strict');
const Simulator = require('./simulator');
const Thread = require('./thread_design');
const {compileSource} = require('../scripts/build_amoeba_flag');

const taskSource = `abstraction ide.TaxiTask {
capabilities { SELF E, ide.PrivateState RW }
method Run() {
    LOAD CR7, CR6, #0
    TPERM CR7, EXACT, CR6
    BRANCHNE bad_self
    LOAD CR7, CR6, #1
    DREAD DR2, CR7, #0
    IADD DR2, DR2, #1
    DWRITE DR2, CR7, #0
    IADD DR3, DR0, #731
    DWRITE DR3, CR5, #1
    IADD DR15, DR0, #977
    IADD DR1, DR0, #0
    RETURNAL #0
bad_self:
    HARDFAULT "Taxi task SELF differs from active E identity"
}
}`;

function foundation() {
    const sim = new Simulator(), layout = Thread.layout(512,128);
    const task = compileSource(taskSource);
    // Reset only the task-visible heap. Private frames/homes remain capability
    // inaccessible; this is a foundation check, not the full cleanup certificate.
    const clean = `
    IADD DR10, DR0, #0
clear_heap_LABEL:
    DWRITE DR0, CR5, #0, DR10
    IADD DR10, DR10, #1
    MCMP DR10, #${layout.heapWords}
    BRANCHLO clear_heap_LABEL
${[0,1,2,3,4,7,8,9,10,11].map(r=>`    LOAD CR${r}, NULL`).join('\n')}
${Array.from({length:15},(_,i)=>`    IADD DR${i+1}, DR0, #0`).join('\n')}
    MCMP DR0, #0
`;
    const root = compileSource(`abstraction ide.TaxiRoot {
capabilities { SELF E, ide.TaskA E, ide.TaskB E }
method Run() {
${[1,2,1].map((row,i)=>clean.replaceAll('LABEL',String(i))+`
    CALL CR6[ide.Task${row===1?'A':'B'}], #0
`).join('\n')}
    HALT
}
}`);
    const slots={thread:40,root:41,a:42,b:43,sa:44,sb:45};
    const bases={thread:4096,root:8192,a:16384,b:32768,sa:6000,sb:6064};
    const gt=(slot,rights='')=>sim.createGT(0,slot,
        Object.fromEntries([...rights].map(p=>[p,1])),1)>>>0;
    function install(slot,base,words) {
        sim.memory.set(words,base);
        sim.withNamespaceWrite('isolated taxi foundation',()=>
            sim.writeNSEntry(slot,base,words.length-1,0,0,1,0,words[0]&255,0));
    }
    const thread=Array(512).fill(0); thread[0]=sim.packLumpHeader(3,128,12,2);
    install(slots.thread,bases.thread,thread);
    install(slots.root,bases.root,root.words);
    for(const [name,state] of [['a','sa'],['b','sb']]){
        install(slots[name],bases[name],task.words);
        install(slots[state],bases[state],Array(64).fill(0));
        sim.memory.set([gt(slots[name],'E'),gt(slots[state],'RW')],
            bases[name]+task.words.length-task.cc);
    }
    sim.memory.set([gt(slots.root,'E'),gt(slots.a,'E'),gt(slots.b,'E')],
        bases.root+root.words.length-root.cc);
    sim.bootComplete=true;sim.mElevation=false;sim.programCapabilities=null;
    sim.petNameMemory.clear();sim.callStack=[];
    sim.cr=Array.from({length:16},()=>({word0:0,word1:0,word2:0,word3:0,m:0}));
    sim.dr.fill(0);
    sim._writeCR(12,gt(slots.thread),sim.readNSEntry(slots.thread));
    sim.cr[5]={word0:gt(slots.thread,'RW'),word1:bases.thread+layout.heapStart,
        word2:layout.heapWords-1,word3:0,m:0};
    sim._currentThreadSlot=slots.thread;sim._liveThreadOwned=true;
    const rootFrame=sim._formatThreadRootSentinel(bases.thread,layout,gt(slots.root,'E'),{image:true});
    assert(rootFrame);
    sim.sto=layout.stackEnd-2;
    sim._installLumpHeaderContext(sim.parseGT(gt(slots.root,'E')),slots.root,
        sim.readNSEntry(slots.root),sim.parseLumpHeader(root.words[0]),gt(slots.root,'E'));
    sim.pc=root.words[1]-1;sim.halted=false;
    assert(!sim.abstractionRegistry&&!sim.systemAbstractions&&!sim.deviceAbstractions);
    assert.equal(Reflect.ownKeys(sim.nsHandlers).length,0);
    assert(!sim.irqState.timerArmed&&!sim.irqState.irqActive);
    let fault=null;sim.on('fault',e=>fault=e);
    const entries=[],trace=[];
    for(let n=0;n<10000&&!sim.halted&&!fault;n++){
        const slot=sim.cr[14].word0&65535;
        if([slots.a,slots.b].includes(slot)&&sim.pc===task.words[1]-1){
            entries.push({slot,self:sim.cr[6].word0>>>0,
                data:Array.from(sim.dr),caps:sim.cr.map(c=>({...c})),
                heap:Array.from(sim.memory.slice(bases.thread+layout.heapStart,
                    bases.thread+layout.heapEnd+1))});
        }
        trace.push({slot,pc:sim.pc,word:sim.memory[sim.cr[14].word1+1+sim.pc]>>>0});
        sim.step();
    }
    return {sim,fault,entries,trace,slots,bases,task,root};
}
if(require.main===module){
    const f=foundation();
    assert.equal(f.fault,null,JSON.stringify(f.fault));
    assert(f.sim.halted,'native root must terminate');
    assert.deepEqual(f.entries.map(e=>e.slot),[f.slots.a,f.slots.b,f.slots.a]);
    assert.equal(f.sim.memory[f.bases.sa],2);
    assert.equal(f.sim.memory[f.bases.sb],1);
    for(const e of f.entries){
        assert.equal(e.self&65535,e.slot);
        assert(e.data.every(v=>v===0),'no previous passenger data registers');
        assert(e.heap.every(v=>v===0),'no previous passenger scratch');
        for(const r of [0,1,2,3,4,7,8,9,10,11])
            assert.equal(e.caps[r].word0,0,'no previous passenger general capability');
    }
    console.log('PASS native task A -> task B -> task A, private SELF bindings, preserved instance counts, cleared entry registers and heap');
}
module.exports={foundation,taskSource};
