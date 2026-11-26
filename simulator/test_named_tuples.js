'use strict';
const assert = require('node:assert/strict');
const C = require('./cloomc_compiler');
const B = require('./lump_builder');
const G = require('./symbolic-lump-guard');
const N = require('./named-tuples');
const A = require('./assembler');
const source = `abstraction ide.TupleCounter {
capabilities { SELF E }
tuples { Turn: U32 = 1; Progress { count: I32 = -2; } }
method Next() {
 DREAD DR3, Turn
 IADD DR4, DR3, #1
 DWRITE DR4, Turn
 DREADNE DR5, Progress.count
 IADD DR1, DR0, #0
 RETURNAL #0
}
}`;
function compile(text = source) {
    const result = new C().compile(text);
    assert.deepEqual(result.errors,[]);
    const lump = B.buildLump(result);
    const api = B.buildApiDefinition(result,lump.words);
    const words = B.embedSelfDefinition(lump.words,api,text,2,'cloomc');
    return {result,api,words};
}
const c = compile();
assert.equal(c.api.symbolic_binding.tuples.accesses.length,3);
assert.equal(G.validate(c.words).contract.tuples.requirements[1].fields[0].initial,-2);
assert.deepEqual(N.contract(c.result),B.buildSymbolicBinding(c.result));
for (const s of c.api.symbolic_binding.tuples.accesses)
    assert.equal(c.words[s.word_offset],0xf7000000);
for (const text of [
    source.replace('Turn: U32 = 1;','Turn: U32 = 1; turn: U32 = 2;'),
    source.replace('Turn: U32 = 1;','Turn: U32 = -1;'),
    source.replace('Turn: U32 = 1;','Turn: Inform = 1;'),
    source.replace('Turn: U32 = 1;','Turn: U32 = 4294967296;'),
    source.replace('Progress.count','Progress.missing'),
    source.replace('DREAD DR3, Turn','DREAD DR16, Turn'),
    source.replace('Progress { count: I32 = -2; }','Progress { count: I32 = 0; COUNT: I32 = 1; }'),
    source.replace('tuples {','tuples {\n Bad: utf8 = 1;'),
]) assert(new C().compile(text).errors.length,text);
const numeric = compile(source.replace('DREAD DR3, Turn','DREAD DR3, CR5, #17')
    .replace('DWRITE DR4, Turn','DWRITE DR4, CR5, #17')
    .replace('DREADNE DR5, Progress.count','DREADNE DR5, CR5, #18'));
const expected = new A().assemble('DREAD DR3, CR5, #17').words[0];
assert.equal(numeric.result.methods[0].code[0],expected);
for (const mutate of [
    x=>x.api.symbolic_binding.tuples.accesses[0].word_offset=99999,
    x=>x.api.symbolic_binding.tuples.accesses[0].name='Unknown',
    x=>x.api.symbolic_binding.tuples.accesses[0].register=16,
    x=>x.api.symbolic_binding.tuples.requirements[0].fields[0].initial=-1,
]) {
    const x = compile(); mutate(x);
    const b = B.buildLump(x.result);
    const words = B.embedSelfDefinition(b.words,x.api,source,2);
    assert.throws(()=>G.validate(words));
}
const TT=require('./thread-tuple-design');
// The separately reviewed root-Amoeba dialect stays intact without creating a
// second authoritative contract for ordinary portable/local-instance source.
assert.equal(compile().result.tupleContract,undefined);
const commentedDialect=new C().compile('/*\nDREAD DR3, thread.self.Turn\n*/\n'+source);
assert.deepEqual(commentedDialect.errors,[]);
assert.equal(commentedDialect.tupleContract,undefined,
    'comments cannot select a different tuple authority/initialization contract');
assert(commentedDialect.tupleRequirements.length);
const rootDialect=new C().compile(
    'abstraction ide.RootTupleProbe {\\ncapabilities { SELF E }\\ntuples { Turn: U32 = 1; }\\nmethod Run() {\\nDREAD DR3, thread.self.Turn\\nRETURNAL #0\\n}\\n}'.replace(/\\n/g,'\n'),
    [],{tupleLayout:{thread:'fixture.Thread',instance:'thread.self',heapWords:4,
        reservations:[{name:'Turn',type:'U32',offset:2,words:1,initial:1}]}});
assert.deepEqual(rootDialect.errors,[]);
assert.equal(rootDialect.tupleContract.status,'bound');
assert.equal(rootDialect.tupleRequirements,undefined);
assert.deepEqual(TT.validate([{name:'ide.threads.Turn',offset:7,policy:'initialize',
    fields:[{name:'value',type:'uint32',size:1,initial:1}]}],32),[]);
assert(TT.validate([{name:'ide..threads.Turn',offset:7,policy:'initialize',
    fields:[{name:'value',type:'uint32',size:1,initial:1}]}],32).length);
console.log('PASS named tuple declarations, types, names, native forms, metadata and qualified reservations');
module.exports={source,compile};
