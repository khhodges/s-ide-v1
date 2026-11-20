'use strict';
// Offline verification for this bounded, resident, cooperative candidate.
// NOT a new scheduler, interrupt mask, ISA interlock, or runtime service.
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
function verifyMethod(words,{calls=false}={}) {
    const visited=new Set(), pending=[0];
    while(pending.length){
        const pc=pending.pop();
        assert(pc>=0&&pc<words.length,'RTC control flow escaped method');
        if(visited.has(pc))continue;
        visited.add(pc);
        const w=words[pc]>>>0,op=w>>>27,cond=(w>>>23)&15;
        if(op===23){
            assert.equal((w>>>19)&15,0,'RTC computed branch');
            assert.equal(w&0x40000,0,'RTC backward branch');
            const distance=w&0x3ffff;
            assert(distance>0,'RTC nonterminating branch');
            pending.push(pc+distance);
            if(cond!==14)pending.push(pc+1);
        }else if(op===3){
            assert.equal(cond,14,'RTC conditional RETURN not admitted');
        }else if(w===0xf7000000){
            // HardFault terminates immediately, independently of RTC.
        }else{
            assert([0,1,2,6,16,17,18,19,20,21,22,24,25].includes(op),
                `RTC forbidden opcode ${op}`);
            if(op===2)assert(calls&&[0x17040021,0x17040041].includes(w),
                'RTC only exact calls to Amoeba Retrieve/Save are admitted');
            if(op===0)assert(((w>>>19)&15)<12,'RTC privileged capability destination');
            pending.push(pc+1);
        }
    }
    return visited.size;
}
function verifyServices(built) {
    const records=[];
    for(const [key,calls,names] of [
        ['amoeba',false,['Retrieve','Save']],
        ['queue',true,['Enqueue','Dequeue','Peek','GetInfo']]]) {
        const a=built[key];
        for(const name of names){
            const index=a.compiled.methods.findIndex(m=>m.name===name);
            assert(index>=0,'Missing RTC method');
            const m=a.compiled.methods[index];
            const start=a.words[index+1]-1;
            const final=a.words.slice(start+1,start+1+m.code.length);
            assert.deepEqual(final,m.code,'RTC checks exact final code, not a different source');
            const bound=verifyMethod(final,{calls});
            records.push({artifact:a.api.name,method:name,reachableInstructions:bound});
        }
    }
    // Full call-chain bound: each Queue instruction plus worst-case Amoeba
    // body for each CALL. Forward-only methods exclude recursion and yield.
    const child=Math.max(...records.filter(r=>r.artifact==='ide.Amoeba')
        .map(r=>r.reachableInstructions));
    const maxSteps=Math.max(...built.queue.compiled.methods.map(m=>
        m.code.length+m.code.filter(w=>(w>>>27)===2).length*child));
    return {profile:'resident-cooperative-no-timer-v1',maxSteps,methods:records,
        hashes:['amoeba','queue'].map(key=>({name:built[key].api.name,
            sha256:crypto.createHash('sha256').update(built[key].bytes).digest('hex')}))};
}
function verifyFixture(f) {
    const s=f.sim;
    assert(s.bootComplete,'RTC requires completed activation');
    assert(s.irqState&&!s.irqState.timerArmed&&!s.irqState.irqActive,'RTC timer/IRQ not admitted');
    assert(!s.abstractionRegistry&&!s.systemAbstractions&&!s.deviceAbstractions,
        'RTC host dispatch/lazy service callbacks not admitted');
    assert(s.nsHandlers && Reflect.ownKeys(s.nsHandlers).length===0 &&
        [null,Object.prototype].includes(Object.getPrototypeOf(s.nsHandlers)) &&
        !Object.values(f.slots).flat().some(slot=>s.nsHandlers[slot]),
        'RTC Namespace host handlers not admitted');
    assert(!s.awaitingLump,'RTC pending external fetch not admitted');
    const certificate=verifyServices(f.artifacts);
    for(const key of ['amoeba','queue']){
        const a=f.artifacts[key],base=f.bases[key];
        assert.deepEqual(Array.from(s.memory.slice(base,base+a.words.length-a.cc)),
            a.words.slice(0,-a.cc),'RTC installed bytes mismatch');
        const entry=s.readNSEntry(f.slots[key]);
        assert.equal(entry.word0_location,base,'RTC relocated code not checked');
    }
    assert.equal(s.memory[f.bases.queue+f.artifacts.queue.words.length-1],
        f.gt(f.slots.amoeba,'E'),'Queue must bind the exact native Amoeba');
    for(const entry of f.stores){
        assert.equal(s.memory[f.amoebaCaps+entry.threadRow],
            f.gt(f.slots.thread[entry.thread]),'Wrong Thread generation binding');
        assert.equal(s.memory[f.amoebaCaps+entry.dataRow],f.gt(entry.slot,'RW'));
        assert.equal(s.memory[f.amoebaCaps+entry.capRow],f.gt(entry.slot,'LS'));
        const ns=s.readNSEntry(entry.slot);
        assert.equal(ns.word0_location,entry.base);
        assert.equal(s.parseNSWord1(ns.word1_limit).f,0,'Remote instance not admitted');
        assert.equal(s.parseNSWord1(ns.word1_limit).limit,63,'Wrong instance extent');
        assert(entry.base+64<s.NS_TABLE_BASE,'Instance must be local RAM');
    }
    return certificate;
}
module.exports={verifyMethod,verifyServices,verifyFixture};
