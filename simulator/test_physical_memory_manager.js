'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {fixture} = require('../tests/simulator/cr6_contract_fixture');
const Compiler = require('./cloomc_compiler');
const {assembleLump} = require('./lump_assembler');
const {preparePhysicalMemory} = require('./physical-memory-layout');

const input = {commonStart:0xc000, commonEnd:0xd000, recordCapacity:8, allocations:[
    {name:'Boot.Services',start:0,end:256},
    {name:'AliceMallory.Application',start:256,end:512},
    {name:'ide.PhysicalMemoryManager',start:0xc000,end:0xc800},
    {name:'ide.PhysicalMemoryState',start:0xc800,end:0xc900},
    {name:'preallocated.lazy',start:0xc900,end:0xcf00}
]};
const layout = preparePhysicalMemory(input);
assert.equal(layout.freeStart,0xcf00);
assert.equal(layout.freeWords,64);
for (const change of [
    x=>{x.allocations[2].name='not.manager';},
    x=>{x.allocations[4].end=undefined;},
    x=>{x.allocations[3].start=0xc700;},
    x=>{x.allocations[3].end=0xc804;},
    x=>{x.allocations[4].end=0xd004;},
    x=>{x.allocations[4].end=0xd000;}
]) {
    const bad=structuredClone(input); change(bad);
    assert.throws(()=>preparePhysicalMemory(bad));
}
const source=fs.readFileSync(__dirname+'/cloomc/physical_memory_manager.cloomc','utf8');
const compiled=new Compiler().compile(source,[]);
assert.deepEqual(compiled.errors,[]);
assert.doesNotMatch(source.slice(source.indexOf('method CanAllocate')),
    /^\s*(DWRITE|SAVE|CALL|CHANGE|SWITCH)\b/m,
    'preflight contains no writes, subcalls or context transitions');
const image=assembleLump(compiled.methods.map(m=>m.code));
assert.deepEqual(image.errors||[],[]);

function setup() {
    const f=fixture(true), s=f.sim;
    const state=0x3000, pool=0x3400;
    s.withNamespaceWrite('isolated PhysicalMemoryManager fixture',()=>{
        s.writeNSEntry(43,state,255,0,0,1,0,0,0);
        s.writeNSEntry(44,pool,63,0,0,1,0,0,0);
    });
    // Existing JS core uses word-addressed descriptors; returned addresses are
    // physical bytes. This test makes no byte-addressed RTL or cross-root claim.
    s.memory.set(layout.state,state);
    s.memory[state+3]=pool*4;
    s.memory.fill(0xdeadbeef,pool-1,pool+65);
    const gt=slot=>s.createGT(0,slot,{R:1,W:1},1);
    const manager=f.install(30,image.buf.slice(1),[gt(43),gt(44)]);
    const callers=[0,1,2,3].map((_,i)=>f.compile(31+i,
        `LOAD CR1, CR6, #1\nCALL CR1, #${i}\nHALT`,[manager.gt]));
    function invoke(method,a=0,b=0) {
        f.activate(callers[method]); s.pc=1; s.halted=false;
        s.dr[2]=a;s.dr[3]=b;s.dr[5]=123;
        let fault=null;
        s.fault=(type,message)=>{fault={type,message};s.halted=true;};
        let steps=0;
        while(!s.halted && steps++<20000) s.step();
        assert(steps<20000,'bounded completion');
        assert.equal(s.dr[5],123,'preserve heap pointer');
        return {fault,status:s.dr[1],address:s.dr[2]>>>0,ticket:s.dr[3]>>>0};
    }
    return {s,state,pool,invoke};
}
{
    const {s,state,pool,invoke}=setup();
    assert.equal(invoke(2).address,64);
    const a=invoke(0,8),b=invoke(0,16);
    assert.equal(a.fault,null);assert.equal(a.status,0);
    assert.equal(a.address,pool*4);
    assert.equal(b.address,(pool+8)*4);
    assert.notEqual(a.ticket,b.ticket);
    assert(s.memory.slice(pool,pool+24).every(w=>w===0));
    assert.equal(s.memory[pool-1],0xdeadbeef);
    assert.equal(s.memory[pool+64],0xdeadbeef);
    assert.equal(invoke(2).address,40);
    const snapshot=Array.from(s.memory.slice(state,state+256));
    assert(invoke(0,65).fault);
    assert.deepEqual(Array.from(s.memory.slice(state,state+256)),snapshot);
    assert(invoke(1,a.address+4,a.ticket).fault);
    assert.equal(invoke(1,a.address,a.ticket).fault,null);
    assert(invoke(1,a.address,a.ticket).fault);
    const c=invoke(0,4);
    assert.equal(c.address,a.address);
    assert.notEqual(c.ticket,a.ticket);
    assert(invoke(1,a.address,a.ticket).fault,'old ticket cannot release reused block');
    assert.equal(invoke(2).address,40,'whole reused block remains allocated');
    assert.equal(invoke(1,c.address,c.ticket).fault,null);
    assert.equal(invoke(1,b.address,b.ticket).fault,null);
    const info=invoke(2);
    assert.equal(info.address,64); assert.equal(info.ticket,40);
    assert(invoke(0,0).fault);
    assert(invoke(1,c.address,0).fault,'zero ticket is never releasable');
    s.memory[state+5]=0xffffffff;
    assert(invoke(0,1).fault,'ticket never wraps');
}
{
    const {s,state,invoke}=setup();
    for(let i=0;i<8;i++) assert.equal(invoke(0,1).fault,null);
    const before=Array.from(s.memory.slice(state,state+256));
    assert(invoke(0,1).fault,'finite record table cannot overflow');
    assert.deepEqual(Array.from(s.memory.slice(state,state+256)),before);
}
{
    const {s,state,pool,invoke}=setup();
    const before=Array.from(s.memory.slice(state,pool+65));
    for(const [words,status,capacity] of [[8,0,8],[64,0,64],[65,18,0]]) {
        const r=invoke(3,words);
        assert.equal(r.fault,null);
        assert.equal(r.status,status);
        assert.equal(r.address,words,'requested size preserved');
        assert.equal(r.ticket,capacity);
        assert.deepEqual(Array.from(s.memory.slice(state,pool+65)),before,'read-only preflight');
    }
    for(const words of [0,0x40000000,0xffffffff]) {
        assert(invoke(3,words).fault,'invalid sizes fail closed');
        assert.deepEqual(Array.from(s.memory.slice(state,pool+65)),before);
    }
    const a=invoke(0,16);
    invoke(1,a.address,a.ticket);
    const released=Array.from(s.memory.slice(state,pool+65));
    assert.equal(invoke(3,8).ticket,16,'reuse entire released record');
    assert.deepEqual(Array.from(s.memory.slice(state,pool+65)),released);
    const b=invoke(0,8);
    assert.equal(b.address,a.address);
    for(let i=0;i<7;i++) assert.equal(invoke(0,1).status,0);
    const full=Array.from(s.memory.slice(state,pool+65));
    assert.equal(invoke(3,1).status,18,'record exhaustion despite free bytes');
    assert.deepEqual(Array.from(s.memory.slice(state,pool+65)),full);
    invoke(1,b.address,b.ticket);
    assert.equal(invoke(3,16).status,0,'released record usable without unused record');
    assert.equal(invoke(3,17).status,18,'no splitting/coalescing or record reuse by size guess');
}
for(const change of [
    s=>{s.memory[0x3000+5]=0;},
    s=>{s.memory[0x3000+5]=0xffffffff;},
    s=>{s.memory[0x3000+3]|=1;},
    s=>{s.memory[0x3000+3]=0xfffffff0;},
    s=>{s.memory[0x3000+9]=3;},
]) {
    const {s,state,pool,invoke}=setup();
    change(s);
    const before=Array.from(s.memory.slice(state,pool+65));
    assert(invoke(3,8).fault,'bad state is not normal NO_SPACE');
    assert.deepEqual(Array.from(s.memory.slice(state,pool+65)),before);
}
console.log('PASS native Allocate/Release/GetInfo/CanAllocate, no-write preflight, reuse, bounds and record exhaustion');
