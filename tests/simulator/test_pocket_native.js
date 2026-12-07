'use strict';
// Actual native CLOOMC services in private simulator RAM. No host service
// implementation, saved-library mutation, installed image or board I/O.
const assert = require('node:assert/strict');
const Compiler = require('../../simulator/cloomc_compiler');
const Assembler = require('../../simulator/assembler');
const {assembleLump} = require('../../simulator/lump_assembler');
const {fixture,Sim} = require('./cr6_contract_fixture');
const {buildSource} = require('../../scripts/pocket_native_source');
const Values = require('../../simulator/pocket-values');
const Codec = require('../../scripts/r1_value_codec');
const compiled = new Compiler().compile(buildSource(),[]);
assert.deepEqual(compiled.errors,[]);
const words = compiled.methods.reduce((sum,m)=>sum+m.code.length+1,0);
assert(words<=4096,`${words} exceeds native executable ceiling`);
const offsets=new Map(); let heapWords=0;
for (const tuple of compiled.tupleRequirements)
    for (const field of tuple.fields) offsets.set(`${tuple.name}.${field.name}`,heapWords++);
assert(heapWords<=691);
function asm(source) {
    const out=new Assembler().assemble(source); assert.deepEqual(out.errors,[]); return out.words;
}
const localized=compiled.methods.map(m=>{
    const code=m.code.slice();
    for(const site of m.tupleAccesses)
        code[site.addr]=asm(`${site.operation} DR${site.register}, CR5, #${offsets.get(site.name)}`)[0];
    return code;
});
const lump=assembleLump(localized);
assert.deepEqual(lump.errors||[],[]);
function execute(name,a,b,{mutate=null,expectFault=false}={}) {
    const {sim,install,compile,activate}=fixture(true);
    const service=install(31,lump.buf.slice(1));
    const index=compiled.methods.findIndex(m=>m.name===name);
    const caller=compile(30,`LOAD CR1, CR6, #1\nCALL CR1, #${index}\nHALT`,[service.gt]);
    activate(caller); sim.pc=1; sim.fault=Sim.prototype.fault;
    for(let i=0;i<heapWords;i++) sim.memory[sim.cr[5].word1+i]=0;
    const input=Values.literal(a).concat(Values.literal(b||'0'));
    if(mutate)mutate(input);
    input.forEach((v,i)=>sim._writeDR(i+2,v));
    for(let i=11;i<16;i++) sim._writeDR(i,0xabc000+i);
    let steps=0;
    while(!sim.halted && steps++<500000) sim.step();
    assert(sim.halted,'native bounded watchdog');
    if(expectFault)assert.equal(sim.faultLog.at(-1)?.type,'INVALID_OP');
    else assert.deepEqual(sim.faultLog,[],`${name}(${a},${b}) native fault`);
    for(let i=11;i<16;i++) assert.equal(sim.dr[i],0xabc000+i,`DR${i} untouched`);
    return {sim,steps,active:sim.memory[sim.cr[5].word1+offsets.get('native0.active')]};
}
if(require.main===module) {
let checks=0,maxSteps=0;
for(const [name,a,b,expected,status=0] of [
    ['Add','125.5','10','135.5'], ['Add','2','3','5'],
    ['Add','1e99','1e-99','1e99'], ['Add','-2','-3','-5'],
    ['Add','-2','3','1'], ['Add','0','-1e-99','-1e-99'],
    ['Subtract','1e99','1e99','0'], ['Subtract','1.000000001','1','1e-9'],
    ['Subtract','1','1.000000001','-1e-9'], ['Subtract','386.5','10','376.5'],
    ['Multiply','125.5','3','376.5'], ['Multiply','-2','3','-6'],
    ['Multiply','0','1e99','0'], ['Multiply','1e99','10',null,4],
    ['Multiply','1e-99','0.1',null,5],
    ['Divide','386.5','2','193.25'], ['Divide','1','3','0.3333333333'],
    ['Divide','2','3','0.6666666667'], ['Divide','1','0',null,3],
    ['Divide','0','0',null,3], ['Negate','0',null,'0'], ['Negate','125.5',null,'-125.5'],
]) {
    const {sim,steps}=execute(name,a,b); maxSteps=Math.max(maxSteps,steps);
    assert.equal(sim.dr[1],status,`${name}(${a},${b}) status`);
    if(!status) assert.deepEqual(Array.from(sim.dr.slice(2,4)),Values.literal(expected),
        `${name}(${a},${b}) expected ${expected}`);
    checks++;
}
for(const [a,expected] of [
    ['0','0'],['386.5','386.5'],['10','10'],['1000000000','1000000000'],
    ['0.0001','0.0001'],['0.00001','1E-05'],['-9.999999999e99','-9.999999999E+99'],
    ['1.2345','1.2345'],['-10','-10'],['0.5','0.5'],['1e10','1E+10'],
]) {
    const {sim,steps}=execute('Display',a); maxSteps=Math.max(maxSteps,steps);
    assert.equal(sim.dr[1],0);
    let text='';
    for(let i=2;i<8;i+=2) text+=Codec.decode(Array.from(sim.dr.slice(i,i+2)),4).value;
    assert.equal(text,expected,`Display(${a})`);
    assert.equal(sim.dr[8],expected.length);
    checks++;
}
for(const [name,index] of [['Add',0],['Add',2],['Display',0],['Negate',0]]) {
    const out=execute(name,'125.5','3',{mutate:input=>{input[index]^=1;},expectFault:true});
    assert.equal(out.active,1,'detected integrity fault does not falsely release workspace');
    checks++;
}
console.log(JSON.stringify({checks,nativeExecutableWords:words,heapWords,maxSteps,
    runtime:'native fetched CLOOMC',physicalFpgaTested:false}));
}
module.exports={compiled,localized,offsets,heapWords,execute};
