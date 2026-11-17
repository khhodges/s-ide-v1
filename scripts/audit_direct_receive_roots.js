'use strict';
// Offline coverage probe, not an acceptance test or a live provisioning tool.
// Exit 2 means the alias counterexample was reproduced; exit 0 only means this
// individual case was retained, not that the complete reuse proof is closed.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {fixture,action,S,B}=require('../simulator/amoeba_readonly_fixture');
const Thread=require('../simulator/thread_design');
const body=[action(0),action(1),action(2),action(0,S.b)].join('\n');
function probe(pin) {
    const f=fixture({body,pin}), run=f.run();
    assert.equal(run.fault,undefined,run.fault?.message);
    const results=Array.from(f.s.memory.slice(B.results,B.results+f.s.memory[B.results+62]));
    assert.equal(results.length,4);
    const home=f.s.memory[B.user+Thread.layout(256,64).capsStart+1]>>>0;
    return {f,results,home};
}
const control=probe('home');
assert.equal(control.results[2],1,'same-slot saved reference must retain the body');
const alias=probe('alias');
assert.equal(alias.home&0xffff,S.alias,'alias reference must survive in a checked Thread home');
const entry=alias.f.s.readNSEntry(S.alias);
assert(alias.f.s.validateMAC(entry),'test alias must have a valid descriptor');
assert.equal(entry.word0_location,B.pool);
assert.equal(alias.f.s.parseNSWord1(entry.word1_limit).gtSeq,7);
const missed=alias.results[2]===0;
if(missed) {
    assert.equal(alias.results[3],0,'new body must have been admitted into reused storage');
    assert.deepEqual(Array.from(alias.f.s.memory.slice(B.pool,B.pool+alias.f.size)),
        alias.f.records.get(S.b));
} else {
    assert.equal(alias.results[2],1,'unexpected collection outcome');
}
const report={
    status:missed?'BLOCKED_ALIAS_COVERAGE':'INDIVIDUAL_ALIAS_CASE_RETAINED',
    gateRProved:false,
    evidence:'Native lifecycle instructions in the existing isolated JS fixture; not RTL or a saved-image replay',
    sameSlotCollectStatus:control.results[2],
    aliasCollectStatus:alias.results[2],
    replacementLoadStatus:alias.results[3],
    savedAliasSlot:alias.home&0xffff,
    aliasDescriptorStillNamesReusedRange:missed,
    limitation:'Synthetic alias is provisioned before execution. Final-image alias admissibility is not established.',
    requiredResolution:'Prove all such overlapping aliases absent, or retain their ranges through complete native reference coverage. Do not infer safety from slot-only checks.',
};
const output=path.resolve(__dirname,'../generated-artifacts/direct-reception');
fs.mkdirSync(output,{recursive:true});
fs.writeFileSync(path.join(output,'root-coverage.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(report,null,2));
if(missed) process.exitCode=2;
