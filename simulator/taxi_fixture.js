'use strict';
const assert=require('node:assert/strict');
const Simulator=require('./simulator');
const Thread=require('./thread_design');
const Sources=require('./taxi_sources');
const SLOT={queue:40,root0:41,root1:42,thread0:43,thread1:44,state:45,
    events:46,output:47,rootState0:48,rootState1:49,task:50,own:60,gate:66,display:72};
const BASE={state:4096,events:4160,output:4224,rootState0:4288,
    rootState1:4352,display:4416,own:4608,thread0:8192,thread1:8704,code:16384};
// order[i] seeds the publication sequence of task i; equal priorities are served
// in that sequence, not in task-index order.
function fixture({transform={},priorities=[3,3,2,2,1,1],statuses=[1,1,1,1,1,1],artifacts=null,probeTask=null,
    order=[1,2,3,4,5,6]}={}){
    const s=new Simulator(),layout=Thread.layout(512,128),programs={};
    const raw=Sources.sources(layout.heapWords);
    for(const [key,source]of Object.entries(raw))programs[key]=artifacts?artifacts[key]:
        require('../scripts/build_amoeba_flag').compileSource(transform[key]?transform[key](source):source);
    const gt=(slot,rights='')=>s.createGT(0,slot,
        Object.fromEntries([...rights].map(p=>[p,1])),1)>>>0;
    function install(slot,base,words){
        s.memory.set(words,base);
        s.withNamespaceWrite('isolated native taxi provisioning',()=>
            s.writeNSEntry(slot,base,words.length-1,0,0,1,0,words[0]&255,0));
    }
    for(const name of ['state','events','output','rootState0','rootState1','display'])
        install(SLOT[name],BASE[name],Array(64).fill(0));
    for(let i=0;i<Sources.COUNT;i++){
        install(SLOT.own+i,BASE.own+i*64,Array(64).fill(0));
        s.memory.set([i,[1,2,4,3,2,6][i],0,0],BASE.own+i*64);
        s.memory.set([statuses[i],priorities[i],0,0,0,0,order[i],0],BASE.state+i*8);
    }
    s.memory[BASE.state+60]=Math.max(Sources.COUNT,...order);
    const installed={};let next=BASE.code;
    function code(key,slot,a,caps){
        const base=next;next+=a.words.length+64;
        assert(next<s.NS_TABLE_BASE,'fixture code must fit');
        install(slot,base,a.words);
        s.memory.set([gt(slot,'E'),...caps],base+a.words.length-a.cc);
        assert.equal(caps.length+1,a.cc,key);
        installed[key]={slot,base,a,entry:a.words[1]-1,gt:gt(slot,'E')};
    }
    code('queue',SLOT.queue,programs.queue,[gt(SLOT.state,'RW'),gt(SLOT.events,'RW'),
        ...Array.from({length:6},(_,i)=>gt(SLOT.task+i,'E'))]);
    for(let i=0;i<2;i++)code('root'+i,SLOT['root'+i],programs.root,
        [probeTask===null?0:gt(SLOT.task+probeTask,'E'),gt(SLOT.queue,'E'),gt(SLOT['root'+i],'LS'),
            gt(SLOT['rootState'+i],'RW'),gt(SLOT['thread'+(1-i)])]);
    for(let i=0;i<6;i++)code('gate'+i,SLOT.gate+i,programs['gate'+i],
        [gt(SLOT.queue,'E'),gt(SLOT.task+i,'E')]);
    for(let i=0;i<6;i++)code('task'+i,SLOT.task+i,programs.task,
        [gt(SLOT.own+i,'RW'),gt(SLOT.gate+i,'E'),gt(SLOT.events,'R'),gt(i===4?SLOT.display:SLOT.output,'RW'),
            i===4?gt(SLOT.state,'R'):0]);
    for(let i=0;i<2;i++){
        const base=BASE['thread'+i],p=installed['root'+i],words=Array(512).fill(0);
        words[0]=s.packLumpHeader(3,128,12,2);
        install(SLOT['thread'+i],base,words);
        s.memory[base+layout.capsStart]=p.gt;
        s.memory[base+layout.capsStart+1]=p.gt;
        const sentinel=s._formatThreadRootSentinel(base,layout,p.gt,{image:true});
        assert(sentinel);
        if(i){
            const frame=sentinel.frameAddress-2;
            s.memory[base+frame-1]=p.gt;
            s.memory[base+frame]=s._packFrameWordRaw(p.entry,1,frame);
            s.memory[base+layout.protectedStoOffset]=s._packProtectedIndicator(frame-2,1,{},0);
        }
    }
    s.bootComplete=true;s.mElevation=false;s.programCapabilities=null;
    s.petNameMemory.clear();s.callStack=[];
    s.cr=Array.from({length:16},()=>({word0:0,word1:0,word2:0,word3:0,m:0}));
    s.dr.fill(0);s._writeCR(12,gt(SLOT.thread0),s.readNSEntry(SLOT.thread0));
    s.cr[5]={word0:gt(SLOT.thread0,'RW'),word1:BASE.thread0+layout.heapStart,
        word2:layout.heapWords-1,word3:0,m:0};
    const p=installed.root0;
    s._installLumpHeaderContext(s.parseGT(p.gt),p.slot,s.readNSEntry(p.slot),
        s.parseLumpHeader(p.a.words[0]),p.gt);
    s._currentThreadSlot=SLOT.thread0;s._liveThreadOwned=true;
    s.sto=layout.stackEnd-2;s.pc=p.entry;s.halted=false;
    assert(!s.abstractionRegistry&&!s.systemAbstractions&&!s.deviceAbstractions);
    assert.equal(Reflect.ownKeys(s.nsHandlers).length,0);
    assert(!s.irqState.timerArmed&&!s.irqState.irqActive);
    let fault=null; s.on('fault',e=>fault=e);
    const trips=[];
    function step(){
        assert(!s.awaitingLump,'external resolution forbidden');
        assert(!s.mElevation&&!s.lambdaActive&&!s.lambdaCachedFrame,'no privileged or Lambda context');
        assert(!s.irqState.timerArmed&&!s.irqState.irqActive&&!s.irqState.savedContext,
            'resident cooperative profile excludes IRQ context');
        assert(!s._lazySuspended&&!s._pendingResolves.size&&!s.petNameMemory.size,
            'resident cooperative profile excludes lazy/pet-name services');
        const slot=s.cr[14].word0&65535,thread=s.cr[12].word0&65535;
        if(slot>=SLOT.task&&slot<SLOT.task+6&&s.pc===programs.task.words[1]-1){
            assert(s.dr.every(x=>x===0),'trip entry must have clean DRs');
            for(const r of [0,1,2,3,4,7,8,9,10,11])
                assert(Object.values(s.cr[r]).every(x=>x===0),'entire transient descriptor cleared');
            const base=BASE['thread'+(thread-SLOT.thread0)];
            assert(s.memory.slice(base+1,base+17).every(x=>x===0),'DR homes reset');
            for(const r of [0,1,2,3,4,7,8,9,10,11])
                assert.equal(s.memory[base+layout.capsStart+r],0,'transient GT home reset');
            assert(s.memory.slice(base+layout.heapStart,base+layout.heapEnd+1).every(x=>x===0));
            assert.equal(s.cr[5].word1,base+layout.heapStart);
            assert.equal(s.cr[5].word2,layout.heapWords-1);
            assert.equal(s.cr[5].m,0);
            assert.equal(s.cr[6].word0>>>0,gt(slot,'E'));
            assert.equal(s.cr[6].m,1);
            assert.equal(s.cr[14].word1,installed['task'+(slot-SLOT.task)].base);
            assert.equal(s.cr[12].word0>>>0,gt(thread),'Thread identity retained without data rights');
            assert(s.sto>=layout.stackStart&&s.sto<layout.stackEnd,'machine stack remains in its zone');
            assert.equal(s.memory[base+s.sto+1]>>>0,installed['root'+(thread-SLOT.thread0)].gt,
                'saved caller identity belongs to this taxi root');
            assert.equal(s.cr[14].m,1);
            for(const r of [12,13,15])assert.equal(s.cr[r].m,0);
            for(const r of [13,15])assert(Object.values(s.cr[r]).every(x=>x===0));
            assert.deepEqual ? assert.deepEqual(s.flags,{N:false,Z:true,C:true,V:false}) :
                assert(s.flags.Z&&s.flags.C&&!s.flags.N&&!s.flags.V,'clean entry flags');
            trips.push({task:slot-SLOT.task,thread:thread-SLOT.thread0,step:s.stepCount});
        }
        s.step();
    }
    function run(count=10000){
        for(let i=0;i<count&&!s.halted&&!fault;i++)step();
        return {fault,trips};
    }
    function event(id,value){
        assert([1,2,3,5].includes(id),'external device event id');
        assert(s.memory[BASE.events+id]<0xffffffff,'device generation exhausted');
        if(id===3){assert(value===0||value===1,'LED command is 0 or 1');s.memory[BASE.events+8]=value;}
        if(id===5){assert(value===0||value===1,'transmit ready is 0 or 1');s.memory[BASE.events+9]=value;}
        // External device input only, never scheduler/task/root state.
        s.memory[BASE.events+id]++;
    }
    function snapshot(){
        return {fault,trips:trips.slice(-30),events:Array.from(s.memory.slice(BASE.events+1,BASE.events+7)),
            acknowledgements:s.memory[BASE.output+10],ackLed:s.memory[BASE.output+11],
            txReady:s.memory[BASE.events+9],
            output:Array.from(s.memory.slice(BASE.output,BASE.output+6), (v,i)=>i===4?s.memory[BASE.display+4]:v),
            observation:Array.from(s.memory.slice(BASE.display+12,BASE.display+18)),
            tasks:Array.from({length:6},(_,i)=>({
                id:i,status:s.memory[BASE.state+i*8],priority:s.memory[BASE.state+i*8+1],
                event:s.memory[BASE.state+i*8+2],trips:s.memory[BASE.state+i*8+4],
                busy:s.memory[BASE.state+i*8+5],order:s.memory[BASE.state+i*8+6],count:s.memory[BASE.own+i*64+3]})),
            taxis:[0,1].map(i=>({id:i,busy:s.memory[BASE['rootState'+i]+1],
                task:s.memory[BASE['rootState'+i]]})),steps:s.stepCount};
    }
    return {s,run,step,event,snapshot,installed,programs,layout,trips,gt,SLOT,BASE,get fault(){return fault;}};
}
module.exports={fixture,SLOT,BASE};
