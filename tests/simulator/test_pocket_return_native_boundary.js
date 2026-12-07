'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {fixture,checkContext}=require('./cr6_contract_fixture');
const Assembler=require('../../simulator/assembler');
function asm(source){const r=new Assembler().assemble(source);assert.deepEqual(r.errors,[]);return r.words;}
function constant(reg,value){
    return [`IADD DR${reg}, DR0, #${value>>>24}`,...[16,8,0].flatMap(n=>[
        `SHL DR${reg}, DR${reg}, #8`,`IADD DR${reg}, DR${reg}, #${(value>>>n)&255}`])];
}
for(const mask of [0,8,4095]) for(const shadow of [true,false])
test(`native RETURN mask=${mask}, shadow=${shadow}, all DRs and protected control`,()=>{
    const {sim,install,compile,activate}=fixture(true);
    const values=Array.from({length:15},(_,i)=>201+i);
    const body=['LOAD CR3, CR6, #1',...values.flatMap((v,i)=>constant(i+1,v)),`RETURNAL #${mask}`];
    const leaf=compile(32,'HALT');
    const service=install(31,[2,...asm(body.join('\n'))],[leaf.gt]);
    const caller=compile(30,'LOAD CR1, CR6, #1\nMCMP DR0, DR0\nCALL CR1, #0\nHALT',[service.gt]);
    activate(caller);sim.pc=1;
    const heap={...sim.cr[5]},initialSto=sim.sto;let before=null,returned=false;
    for(let n=0;n<256&&!sim.halted;n++){
        const word=sim.memory[sim.cr[14].word1+1+sim.pc]>>>0;
        if((word>>>27)===2)before={...sim.flags};
        if((word>>>27)===3&&!shadow){
            const index=sim.callStack.findIndex(f=>!f.sentinel&&f.sz===1&&f.frameAddress===sim.sto+2);
            assert(index>=0);sim.callStack.splice(index,1);
        }
        const step=sim.step();
        if(step?.instr?.opcode===3){
            returned=true;checkContext(sim,caller);
            assert.deepEqual(Array.from(sim.dr.slice(1)),values);
            const tb=sim._activeThreadBase();
            assert.deepEqual(Array.from(sim.memory.slice(tb+2,tb+17)),values,'write-through Thread homes match');
            assert.deepEqual(sim.flags,before);
            assert.equal(sim.sto,initialSto);
            assert.deepEqual({...sim.cr[5],m:heap.m},heap);
            assert.equal(sim.cr[3].word0,(mask&8)?leaf.gt:0);
            assert.equal(sim.dr[0],0);
        }
    }
    assert(returned);assert.deepEqual(sim.faultLog,[]);
});
for(const valid of [true,false])
test(`M-window ${valid?'valid':'invalid'} writeback still gates ordinary RETURN`,()=>{
    const {sim,compile,activate}=fixture(true);
    const leaf=compile(31,'RETURNAL #4095');
    const outer=compile(30,'LOAD CR1, CR6, #1\nCALL CR1, #0\nHALT',[leaf.gt]);
    activate(outer);sim.pc=1;
    while(sim.cr[14].word1!==leaf.base)sim.step();
    const gt=valid?leaf.gt:0,entry=sim.readNSEntry(31);
    sim.dr[11]=gt;sim.dr[12]=entry.word0_location;sim.dr[13]=entry.word1_limit;
    sim.dr[14]=sim._integrity32(sim.dr[12],sim.dr[13]);sim.dr[15]=0xabcdef;
    // Trusted gate fixture only: this explicitly arms M to exercise the
    // existing writeback validation; it is not application authority evidence.
    sim.cr[15].m=1;
    const sto=sim.sto,depth=sim.callStack.length;let fault=null;
    sim.fault=(type,message)=>{fault ||= {type,message};};
    const result=sim.step();
    if(valid){
        assert(result);assert.equal(fault,null);checkContext(sim,outer);
        assert.equal(sim.cr[15].word0,gt);
        assert.equal(sim.dr[15],0xabcdef);
    }else{
        assert.equal(result,null);assert.equal(fault.type,'INVALID_OP');
        assert.equal(sim.sto,sto);assert.equal(sim.callStack.length,depth);
        assert.equal(sim.cr[14].word1,leaf.base);
    }
    assert.equal(sim.cr[15].m,0);
});
