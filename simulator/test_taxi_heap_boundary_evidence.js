'use strict';
// Diagnostic reproducer, NOT a passing isolation acceptance test.
// No simulator patches, runtime host writes or mock access checks.
const assert=require('node:assert/strict');
const {fixture,BASE}=require('./taxi_fixture');
function reproduce(instructions){
    const f=fixture({transform:{task:source=>source.replace(
        'method Run() {',`method Run() {\n${instructions}\n HALT`)}});
    f.run(3000);
    assert(f.s.halted&&!f.fault,'probe must reach HALT without a fault to reproduce');
    const base=BASE.thread0;
    return {f,report:{
        heapBase:f.s.cr[5].word1,heapLimit:f.s.cr[5].word2,
        heapEnd:f.s.cr[5].word1+f.s.cr[5].word2,
        stackStart:base+f.layout.stackStart,
        frameAddress:base+496,
        rootE:f.installed.root0.gt,
        dr2:f.s.dr[2],
        frameWord:f.s.memory[base+496],
        fault:f.fault,elevated:f.s.mElevation,
        instructions,
        tail:f.s.output.trim().split('\n').slice(-4)
    }};
}
function evidence(){
    const read=reproduce(' DREAD DR2, CR5, #478');
    assert.equal(read.report.dr2,read.report.rootE,
        'task read the saved root Enter GT outside the heap');
    assert(read.report.frameAddress>read.report.heapEnd);
    const write=reproduce(' IADD DR2, DR0, #731\n DWRITE DR2, CR5, #478');
    assert.equal(write.report.frameWord,731,
        'task rewrote the saved caller frame outside the heap');
    assert.equal(read.report.elevated,false);assert.equal(write.report.elevated,false);
    return {status:'BLOCKED: observed out-of-heap access; not acceptance',
        read:read.report,write:write.report};
}
if(require.main===module)console.log(JSON.stringify(evidence(),null,2));
module.exports={evidence};
