'use strict';
// Isolated provisioning, activation and stepping only. No host service handlers.
const Simulator=require('./simulator');
const Thread=require('./thread_design');
const {compileSource}=require('../scripts/build_amoeba_flag');
const {build,template}=require('../scripts/build_amoeba_named');
function fixture() {
    const artifacts=build(), sim=new Simulator();
    sim.bootComplete=true; sim.mElevation=false;
    sim.programCapabilities=null; sim.petNameMemory.clear(); sim.callStack=[];
    const slots={thread:[40,41,42],stranger:43,amoeba:44,queue:45,payload:46,driver:47};
    const bases={thread:[4096,4608,5120],stranger:5632,amoeba:16384,queue:24576,
        payload:6144,driver:32768};
    const gt=(slot,rights='',seq=0)=>sim.createGT(seq,slot,
        Object.fromEntries([...rights].map(r=>[r,1])),1)>>>0;
    const install=(slot,base,words)=>{
        sim.memory.set(words,base);
        sim.withNamespaceWrite('isolated named-instance provisioning',()=>
            sim.writeNSEntry(slot,base,words.length-1,0,0,1,0,words[0]&255,0));
    };
    const layout=Thread.layout(512,128);
    for(const [slot,base] of [...slots.thread.map((s,i)=>[s,bases.thread[i]]),
        [slots.stranger,bases.stranger]]) {
        const words=Array(512).fill(0);words[0]=sim.packLumpHeader(3,128,12,2);
        install(slot,base,words);
    }
    install(slots.payload,bases.payload,Array(64).fill(0));
    install(slots.amoeba,bases.amoeba,artifacts.amoeba.words);
    install(slots.queue,bases.queue,artifacts.queue.words);
    for(const [key,a] of [['amoeba',artifacts.amoeba],['queue',artifacts.queue]])
        sim.registerNativeFaultDiagnostics(a.words.slice(1,1+a.cw),bases[key]+1,true);
    const caps=Array(artifacts.amoeba.cc).fill(0);caps[0]=gt(slots.amoeba,'E');
    const stores=artifacts.binding.entries.map((entry,i)=>{
        const slot=60+i,base=8192+i*64,words=template();
        words[59]=gt(slot,'E');
        install(slot,base,words);
        const thread=artifacts.binding.contexts.findIndex(c=>c.thread===entry.thread);
        caps[entry.threadRow]=gt(slots.thread[thread]);
        caps[entry.dataRow]=gt(slot,'RW');caps[entry.capRow]=gt(slot,'LS');
        return {...entry,slot,base,thread};
    });
    const amoebaCaps=bases.amoeba+artifacts.amoeba.words.length-artifacts.amoeba.cc;
    sim.memory.set(caps,amoebaCaps);
    sim.memory.set([gt(slots.queue,'E'),gt(slots.amoeba,'E')],
        bases.queue+artifacts.queue.words.length-artifacts.queue.cc);
    let fault=null;
    sim.on('fault',e=>{fault=e;});
    function run(thread,method,{target='queue',name=0,message=0,payload=0,operation=0,
        index=0,work,cut,usePayload=false,driverSource}={}) {
        const driver=compileSource(driverSource || `abstraction test.NamedDriver {
capabilities { SELF E, test.Target E }
method Run() {
 CALL CR6[test.Target], #${method}
 ${usePayload?'DREAD DR3, CR1, #0':''}
 HALT
}
}`);
        install(slots.driver,bases.driver,driver.words);
        sim.memory.set([gt(slots.driver,'E'),gt(slots[target],'E')],
            bases.driver+driver.words.length-driver.cc);
        sim.halted=false;sim.callStack=[];sim.faultLog=[];fault=null;
        for(let i=0;i<16;i++)sim.cr[i]={word0:0,word1:0,word2:0,word3:0,m:0};
        sim.dr.fill(0);
        const slot=slots.thread[thread]??slots.stranger;
        const base=bases.thread[thread]??bases.stranger;
        sim._writeCR(12,gt(slot),sim.readNSEntry(slot));
        sim.cr[5]={word0:gt(slot,'RW'),word1:base+layout.heapStart,
            word2:layout.heapWords-1,word3:0,m:0};
        sim._currentThreadSlot=slot;sim._liveThreadOwned=true;
        sim.sto=layout.stackEnd-2;
        sim.memory[base+sim.sto+1]=gt(slots.driver,'E');
        sim.memory[base+sim.sto+2]=sim._packFrameWordRaw(0x7fff,1,layout.stackEnd);
        sim.memory[base+layout.protectedStoOffset]=sim._packProtectedIndicator(sim.sto,1,{},0);
        sim._writeCR(0,gt(slots.driver,'E'),sim.readNSEntry(slots.driver));
        sim._installLumpHeaderContext(sim.parseGT(gt(slots.driver,'E')),slots.driver,
            sim.readNSEntry(slots.driver),sim.parseLumpHeader(driver.words[0]));
        sim.pc=driver.words[1]-1;
        sim.dr[2]=name;sim.dr[3]=message;sim.dr[4]=operation;sim.dr[5]=index;
        if(work)sim.memory.set(work,base+layout.heapStart+1);
        if(payload) {
            const p=sim.parseGT(payload);
            sim._writeCR(1,payload,p.type===2?
                {word0_location:0,word1_limit:0,word3_cache_token:0}:sim.readNSEntry(p.index));
        }
        const trace=[];
        for(let n=0;n<1500;n++){
            const raw=sim.memory[sim.cr[14].word1+1+sim.pc]>>>0;
            trace.push({slot:sim.cr[14].word0&65535,pc:sim.pc,raw});
            sim.step();
            if(cut&&cut(sim,trace))return {cut:true,trace,fault};
            if(fault||sim.halted)return {fault,status:sim.dr[1],message:sim.dr[3],
                count:sim.dr[2],payload:sim.cr[1].word0>>>0,trace};
        }
        throw Error('Native operation failed to terminate');
    }
    return {sim,run,gt,slots,bases,stores,layout,artifacts,caps,amoebaCaps,install};
}
module.exports={fixture};
