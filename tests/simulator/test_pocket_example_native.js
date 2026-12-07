'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const Compiler=require('../../simulator/cloomc_compiler');
const Assembler=require('../../simulator/assembler');
const {assembleLump}=require('../../simulator/lump_assembler');
const {fixture,Sim}=require('./cr6_contract_fixture');
const native=require('./test_pocket_native');
const Values=require('../../simulator/pocket-values');
const Codec=require('../../scripts/r1_value_codec');
const source=fs.readFileSync('simulator/cloomc/pocket_v1_named_values.cloomc','utf8');
const result=new Compiler().compile(source,[]);
assert.deepEqual(result.errors,[]);
assert.equal(result.pocketContract.executableWords,433);
assert.equal(result.pocketContract.service,'calculator.Pocket');
const {sim,install,compile,activate}=fixture(true);
const service=install(31,assembleLump(native.localized).buf.slice(1));
const offsets=new Map();let cursor=native.heapWords;
const base=sim.cr[5].word1;
for(const tuple of result.tupleRequirements)
    for(const field of tuple.fields) {
        offsets.set(`${tuple.name}.${field.name}`,cursor);
        sim.memory[base+cursor++]=field.initial;
    }
assert(cursor<=743,'reviewed total heap ceiling');
const asm=text=>{
    const out=new Assembler().assemble(text);assert.deepEqual(out.errors,[]);return out.words;
};
const method=result.methods[0],code=method.code.slice();
for(const site of method.tupleAccesses)
    code[site.addr]=asm(`${site.operation} DR${site.register}, CR5, #${offsets.get(site.name)}`)[0];
for(const site of method.symbolicCalls) {
    const name=site.full_name.slice('calculator.Pocket.'.length);
    const index=native.compiled.methods.findIndex(m=>m.name===name);
    assert.equal(result.pocketContract.methodIndices[name],index);
    // The actual symbolic call form loads its declared C-list row through
    // CR6.M, rather than relying on a host-provided CR1 descriptor.
    code[site.addr]=asm(`capabilities { SELF E, calculator.Pocket E }\nCALL CR6[calculator.Pocket], #${index}`)[0];
    assert.equal((code[site.addr]>>>5)&127,index+1);
}
const caller=install(30,[2,...code],[service.gt]);
const outer=compile(28,'LOAD CR1, CR6, #1\nCALL CR1, #0\nHALT',[caller.gt]);
activate(outer);sim.pc=1;sim.fault=Sim.prototype.fault;
let steps=0,returns=0;
while(!sim.halted&&steps++<500000){
    const s=sim.step();if(s?.instr?.opcode===3)returns++;
    if(!(steps%256))sim.output='';
}
assert(sim.halted);assert.deepEqual(sim.faultLog,[]);
assert.equal(sim.dr[1],0);assert.equal(returns,7,'six native services and outward caller');
for(const [i,value] of ['125.5','3','10','386.5','376.5','193.25','-10'].entries()) {
    const offset=offsets.get(`pv${i}.hi`);
    assert.deepEqual(Array.from(sim.memory.slice(base+offset,base+offset+2)),Values.literal(value));
}
let text='';
for(let reg=2;reg<=6;reg+=2)text+=Codec.decode(Array.from(sim.dr.slice(reg,reg+2)),4).value;
assert.equal(text,'386.5');assert.equal(sim.dr[8],5);
console.log(JSON.stringify({example:'386.5',steps,returns,heapWords:cursor,
    publicCompilePassed:true,nativeServices:true,savedLibraryFlow:false,physicalFpgaTested:false}));
