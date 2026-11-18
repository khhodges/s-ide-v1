'use strict';
// Only provisioning and real instruction stepping. No service callbacks.
const assert = require('node:assert/strict');
const {buildArtifacts, compileSource} = require('../scripts/build_amoeba_flag');
const Simulator = require('./simulator');
const Thread = require('./thread_design');
const artifacts = buildArtifacts();
const SLOT = {a:40, b:41, stranger:42, amoeba:43, flag:44,
    storeA:45, storeB:46, payload:47, driver:48};
const BASE = {a:4096, b:4608, stranger:5120, storeA:5632, storeB:5696,
    payload:5760, driver:6144, amoeba:16384, flag:32768};

function fixture() {
    const sim = new Simulator();
    sim.bootComplete = true;
    sim.mElevation = false;
    sim.programCapabilities = null;
    sim.petNameMemory.clear();
    sim.callStack = [];
    const gt = (slot, rights = '', seq = 0) =>
        sim.createGT(seq, slot, Object.fromEntries([...rights].map(r=>[r,1])), 1) >>> 0;
    const install = (slot, base, words) => {
        sim.memory.set(words, base);
        sim.withNamespaceWrite('isolated Amoeba/Flag fixture', () =>
            sim.writeNSEntry(slot, base, words.length - 1, 0, 0, 1, 0, words[0] & 255, 0));
    };
    const layout = Thread.layout(512, 128);
    for (const name of ['a','b','stranger']) {
        const words = Array(512).fill(0);
        words[0] = sim.packLumpHeader(3, 128, 12, 2);
        install(SLOT[name], BASE[name], words);
    }
    for (const name of ['storeA','storeB']) {
        const words = Array(64).fill(0);
        words[0] = sim.packLumpHeader(0, 0, 9, 0);
        words[55] = gt(SLOT[name], 'E');
        install(SLOT[name], BASE[name], words);
    }
    install(SLOT.payload, BASE.payload, Array(64).fill(0));
    const amoeba = artifacts[0], flag = artifacts[1];
    install(SLOT.amoeba, BASE.amoeba, amoeba.words);
    install(SLOT.flag, BASE.flag, flag.words);
    const caps = [
        gt(SLOT.amoeba,'E'), gt(SLOT.a), gt(SLOT.b),
        gt(SLOT.storeA,'RW'), gt(SLOT.storeA,'LS'),
        gt(SLOT.storeB,'RW'), gt(SLOT.storeB,'LS'),
        0, 0, gt(SLOT.stranger),
    ];
    sim.memory.set(caps, BASE.amoeba + amoeba.words.length - amoeba.cc);
    sim.memory.set([gt(SLOT.flag,'E'),gt(SLOT.amoeba,'E')],
        BASE.flag + flag.words.length - flag.cc);
    let fault = null;
    sim.on('fault', e=> { fault = e; });
    function run(thread, target, method, {name=0, message=0, payload=0,
        operation=0, revision=0, cut=null, usePayload=false} = {}) {
        // Fresh test invocation on an explicitly provisioned Thread. Persistent
        // instance bytes survive; only call-driver/Thread activation is fixture setup.
        const driver = compileSource(`abstraction test.FlagDriver {
capabilities { SELF E, test.Target E }
method Run() { CALL CR6[test.Target], #${method}
${usePayload ? 'DREAD DR3, CR1, #0' : ''}
HALT
}
}`);
        install(SLOT.driver, BASE.driver, driver.words);
        sim.memory.set([gt(SLOT.driver,'E'),gt(SLOT[target],'E')],
            BASE.driver + driver.words.length - driver.cc);
        sim.halted = false;
        sim.callStack = [];
        sim.faultLog = [];
        fault = null;
        for (let i=0;i<16;i++) sim.cr[i] = {word0:0,word1:0,word2:0,word3:0,m:0};
        sim.dr.fill(0);
        sim._writeCR(12, gt(SLOT[thread]), sim.readNSEntry(SLOT[thread]));
        sim.cr[5] = {word0:gt(SLOT[thread],'RW'), word1:BASE[thread]+layout.heapStart,
            word2:layout.heapWords-1, word3:0, m:0};
        sim._currentThreadSlot = SLOT[thread];
        sim._liveThreadOwned = true;
        sim.sto = layout.stackEnd - 2;
        sim.memory[BASE[thread]+sim.sto+1] = gt(SLOT.driver,'E');
        sim.memory[BASE[thread]+sim.sto+2] = sim._packFrameWordRaw(0x7fff,1,layout.stackEnd);
        sim.memory[BASE[thread]+layout.protectedStoOffset] =
            sim._packProtectedIndicator(sim.sto,1,{},0);
        sim._writeCR(0,gt(SLOT.driver,'E'),sim.readNSEntry(SLOT.driver));
        sim._installLumpHeaderContext(sim.parseGT(gt(SLOT.driver,'E')), SLOT.driver,
            sim.readNSEntry(SLOT.driver), sim.parseLumpHeader(driver.words[0]));
        sim.pc = driver.words[1]-1;
        sim.dr[2]=name; sim.dr[3]=message; sim.dr[4]=operation; sim.dr[8]=revision;
        if (payload) {
            const p=sim.parseGT(payload);
            sim._writeCR(1,payload,p.type===2
                ? {word0_location:0,word1_limit:0,word3_cache_token:0}
                : sim.readNSEntry(p.index));
        }
        const trace = [];
        for (let steps=0; steps<1500; steps++) {
            const raw=sim.memory[sim.cr[14].word1+1+sim.pc]>>>0;
            trace.push({slot:sim.cr[14].word0&65535, raw});
            sim.step();
            if (cut && cut(sim, trace)) return {cut:true,trace};
            if (fault || sim.halted) {
                return {fault,status:sim.dr[1],message:sim.dr[3],
                    count:sim.dr[2],payload:sim.cr[1].word0>>>0,trace};
            }
        }
        throw Error('Native method failed to terminate');
    }
    return {sim,run,gt,layout,caps,install};
}
function ok(r, status=0) {
    assert.equal(r.fault,null,JSON.stringify(r.fault));
    assert.equal(r.status,status);
    assert(r.trace.some(x=>x.slot===SLOT.amoeba),'real Amoeba instructions executed');
}
{
    const f=fixture();
    let r=f.run('a','flag',0,{message:101,payload:f.gt(SLOT.payload,'R')});
    ok(r);
    ok(f.run('a','flag',0,{message:102}));
    r=f.run('a','flag',3);ok(r);assert.equal(r.count,2);assert.equal(r.message,8);
    r=f.run('a','flag',2);ok(r);assert.equal(r.message,101);
    r=f.run('a','flag',1);ok(r);assert.equal(r.message,101);
    assert.equal(r.payload,f.gt(SLOT.payload,'R'));
    r=f.run('a','flag',1);ok(r);assert.equal(r.message,102);assert.equal(r.payload,0);
    ok(f.run('a','flag',1),1);
    ok(f.run('b','flag',1),1);
}
{
    const f=fixture();
    for(let round=0;round<3;round++) {
        for(let i=0;i<8;i++) ok(f.run('a','flag',0,{message:round*100+i}));
        const before=Array.from(f.sim.memory.slice(BASE.storeA,BASE.storeA+64));
        ok(f.run('a','flag',0,{message:999}),2);
        assert.deepEqual(Array.from(f.sim.memory.slice(BASE.storeA,BASE.storeA+64)),before);
        for(let i=0;i<8;i++) {
            const r=f.run('a','flag',1);ok(r);assert.equal(r.message,round*100+i);
        }
        const empty=Array.from(f.sim.memory.slice(BASE.storeA,BASE.storeA+64));
        ok(f.run('a','flag',1),1);
        assert.deepEqual(Array.from(f.sim.memory.slice(BASE.storeA,BASE.storeA+64)),empty);
        assert(f.sim.memory.slice(BASE.storeA+56,BASE.storeA+64).every(x=>x===0),
            'consumption removes retained queue GTs');
    }
}
{
    const f=fixture();
    ok(f.run('a','flag',0,{message:11}));
    ok(f.run('b','flag',0,{message:22}));
    ok(f.run('a','flag',0,{name:1,message:33}));
    ok(f.run('b','flag',0,{name:1,message:44}));
    for(const [thread,messages] of [['a',[11,44]],['b',[22,33]]])
        for(const message of messages){const r=f.run(thread,'flag',1);ok(r);assert.equal(r.message,message);}
    for(const method of [1,2,3])ok(f.run('a','flag',method,{name:1}),3);
    ok(f.run('a','flag',0,{name:2}),3);
    ok(f.run('stranger','flag',0),3);
    ok(f.run('a','amoeba',2,{name:1,operation:2}),3);
    for(const cr of [2,3,4,7,8,9,10,11])
        assert.equal(f.sim.cr[cr].word0,0,'private storage capability never escapes RETURN');
}
{
    const f=fixture();
    const withB=f.gt(SLOT.payload,'RB');
    ok(f.run('a','flag',0,{payload:withB,message:7}));
    assert.equal(f.sim.memory[BASE.storeA+56],withB&0x7fffffff);
    const r=f.run('a','flag',1);ok(r);assert.equal(r.payload,f.gt(SLOT.payload,'R'));
    ok(f.run('a','flag',0,{message:8}));
    const snapshot=Array.from(f.sim.memory.slice(BASE.storeA,BASE.storeA+64));
    ok(f.run('a','amoeba',2,{operation:1,revision:0}),5);
    assert.deepEqual(Array.from(f.sim.memory.slice(BASE.storeA,BASE.storeA+64)),snapshot);
    f.sim.memory[BASE.storeA+2]=0xffffffff;
    ok(f.run('a','flag',0),6);
    assert.equal(f.sim.memory[BASE.storeA+2],0xffffffff);
    assert.equal(f.sim.memory[BASE.storeA+1],0);
}
{
    // Changed Thread generation cannot acquire the previous identity's store.
    const f=fixture();
    f.sim.memory[BASE.amoeba+artifacts[0].words.length-artifacts[0].cc+1]=f.gt(SLOT.a,'',1);
    ok(f.run('a','flag',0),3);
    assert.equal(f.sim.memory[BASE.storeA+4],0);
}
{
    // Missing write authority fails through the existing machine, not a callback.
    const f=fixture();
    f.sim.memory[BASE.amoeba+artifacts[0].words.length-artifacts[0].cc+3]=f.gt(SLOT.storeA,'R');
    const r=f.run('a','flag',0);
    assert(r.fault);
    assert.equal(f.sim.memory[BASE.storeA+1],0);
    assert.equal(f.sim.memory[BASE.storeA+4],0);
}
{
    const f=fixture();
    f.sim.memory[BASE.amoeba+artifacts[0].words.length-artifacts[0].cc+4]=f.gt(SLOT.storeA,'L');
    const r=f.run('a','flag',0,{message:919,payload:f.gt(SLOT.payload,'R')});
    assert(r.fault,'missing S faults during native SAVE after the dirty marker');
    assert.equal(f.sim.memory[BASE.storeA+1],1);
    assert.equal(f.sim.memory[BASE.storeA+4],0);
    assert(f.run('a','flag',3).fault,'partially written instance cannot be read as committed');
    ok(f.run('b','flag',3));
}
{
    const f=fixture();
    const app=compileSource(`abstraction test.NativeApplication {
capabilities { SELF E, ide.Flag E }
method Run() {
    IADD DR2, DR0, #0
    IADD DR3, DR0, #404
    LOAD CR1, NULL
    CALL CR6[ide.Flag], #0
    RETURNAL #0
}
}`);
    const supervisor=compileSource(`abstraction test.NativeSupervisor {
capabilities { SELF E }
method Run() { HALT }
}`);
    const appBase=49152, supervisorBase=57344, appSlot=49, supervisorSlot=50;
    f.install(appSlot,appBase,app.words);
    f.sim.memory.set([f.gt(appSlot,'E'),f.gt(SLOT.flag,'E')],
        appBase+app.words.length-app.cc);
    f.install(supervisorSlot,supervisorBase,supervisor.words);
    f.sim.memory[supervisorBase+supervisor.words.length-supervisor.cc]=f.gt(supervisorSlot,'E');
    const amoebaCaps=BASE.amoeba+artifacts[0].words.length-artifacts[0].cc;
    f.sim.memory[amoebaCaps+7]=f.gt(appSlot,'E');
    f.sim.memory[amoebaCaps+8]=f.gt(appSlot,'E');
    const root=f.layout.stackEnd-2, sto=root-2, base=BASE.stranger;
    f.sim.memory[base+root+1]=f.gt(supervisorSlot,'E');
    f.sim.memory[base+root+2]=f.sim._packFrameWordRaw(0x7fff,1,f.layout.stackEnd);
    f.sim.memory[base+sto+1]=f.gt(supervisorSlot,'E');
    f.sim.memory[base+sto+2]=f.sim._packFrameWordRaw(supervisor.words[1]-1,1,root);
    f.sim.memory[base+f.layout.protectedStoOffset]=f.sim._packProtectedIndicator(sto,1,{},0);
    f.sim.memory[base+f.layout.capsStart]=f.gt(supervisorSlot,'E');
    const r=f.run('a','amoeba',0);
    ok(r);
    assert.equal(f.sim._currentThreadSlot,SLOT.stranger,'native Start yields to supervisor');
    assert.equal(f.sim.memory[BASE.storeA+4],1);
    assert.equal(f.sim.memory[BASE.storeA+5],404);
    assert(r.trace.some(t=>t.slot===appSlot),'root dispatched compiled application');
    assert(r.trace.some(t=>t.slot===supervisorSlot),'supervisor continuation actually executed');
}
{
    const f=fixture();
    ok(f.run('a','flag',0,{message:9,payload:f.gt(SLOT.payload,'R')}));
    f.sim.withNamespaceWrite('isolated stale-payload test',()=>
        f.sim.writeNSEntry(SLOT.payload,BASE.payload,63,0,0,1,1,0,0));
    const peek=f.run('a','flag',2);
    ok(peek);
    assert.equal(peek.payload,f.gt(SLOT.payload,'R'),'ordinary LOAD retains stale token, not a new grant');
    const r=f.run('a','flag',1,{usePayload:true});
    assert(r.fault,'using the stale returned GT must fail machine validation');
    assert.equal(f.sim.memory[BASE.storeA+4],0,'successful Take is not rolled back by a later consumer fault');
    assert.equal(f.sim.memory[BASE.storeA+1],0);
}
{
    const f=fixture();
    const outform=f.sim.createGT(0,1234,{E:1},2)>>>0;
    ok(f.run('a','flag',0,{message:55,payload:outform}));
    assert.equal(f.sim.memory[BASE.storeA+56],outform);
    const r=f.run('a','flag',1);
    assert(r.fault,'unresolvable Outform follows existing LOAD fault behavior');
    assert.equal(f.sim.memory[BASE.storeA+4],1,'resolution fault occurs before consumption');
    assert.equal(f.sim.memory[BASE.storeA+1],0);
}
{
    // Every publication write is an interruption point; all writes execute
    // natively, then the fixture stops stepping (no rollback or host mutation).
    for(const method of [0,1]) {
        for(let cutAt=1;cutAt<=(method===0?6:7);cutAt++) {
            const f=fixture();
            if(method===1)ok(f.run('a','flag',0,{message:71,payload:f.gt(SLOT.payload,'R')}));
            let writes=0;
            const r=f.run('a','flag',method,{message:72,payload:f.gt(SLOT.payload,'R'),
                cut(sim,trace) {
                    const t=trace.at(-1),op=t.raw>>>27;
                    // Only the private committed store writes, not CR5 snapshots.
                    const source=(t.raw>>>15)&15;
                    if(t.slot===SLOT.amoeba && (op===1 || (op===17&&source===8)))writes++;
                    return writes===cutAt;
                }});
            assert(r.cut,`cut ${method}/${cutAt} reached (${writes} writes)`);
            const dirty=f.sim.memory[BASE.storeA+1];
            if(dirty) {
                const inspect=f.run('a','flag',3);
                assert(inspect.fault,'interrupted publication must fail closed');
            } else {
                const inspect=f.run('a','flag',3);ok(inspect);
                assert.equal(inspect.count,method===0?1:0);
            }
        }
    }
}
console.log('PASS native FIFO, wrap/full/empty, two Threads, endpoints, root/CHANGE, B/NULL/stale/Outform, revision and publication cuts');
module.exports={fixture,SLOT,BASE,ok};
