'use strict';
const assert=require('node:assert/strict');
const {fixture,BASE,SLOT}=require('./taxi_fixture');
const {compileSource}=require('../scripts/build_amoeba_flag');
function runTask(body,options={}){
    const f=fixture({...options,transform:{task:s=>s.replace('method Run() {',
        `method Run() {\n${body}\n HALT`)}});
    f.run(12000);return f;
}
// Bypass compiler register restrictions only to exercise runtime denial.
function access(op,cr,offset){
    const a=compileSource(`abstraction ide.Audit {
capabilities { SELF E }
method Run() {
 ${op} DR2, CR7, #${offset}
 RETURNAL #0
}
}`);
    return 'WORD 0x'+(((a.compiled.methods[0].code[0]&~(15<<15))|(cr<<15))>>>0).toString(16);
}
for(const cr of [12,13,15])for(const op of ['DREAD','DWRITE']){
    const f=runTask(access(op,cr,17));assert(f.fault,`${op} CR${cr}`);
}
for(const offset of [354,478,482,493])for(const op of ['DREAD','DWRITE']){
    const f=runTask(`${op} DR2, CR5, #${offset}`);assert(f.fault,`${op} heap escape ${offset}`);
}
// Read task-owned code is intentional, but code/c-list writes and extracting
// capability rows as data must not grant access to root or other passengers.
for(const body of [access('DWRITE',14,0),'DREAD DR2, CR6, #0',
    'DWRITE DR2, CR6, #0','LOAD CR7, CR6, #6']){
    assert(runTask(body).fault,body);
}
for(const method of [0,2,3,5]){
    assert(runTask(`CALL CR6[ide.ReadyQueue], #${method}`).fault,
        `passenger cannot invoke root queue method ${method}`);
}
assert(runTask('IADD DR2, DR0, #1\n CALL CR6[ide.ReadyQueue], #1').fault,
    'gate cannot register another passenger');
assert(runTask('IADD DR3, DR0, #4\n CALL CR6[ide.ReadyQueue], #4').fault,
    'TOD has no command signal authority');

// Select only MMI, then exercise its exact read-only scheduler binding.
const mmi=runTask('LOAD CR7, CR6, #5\n DWRITE DR0, CR7, #0',
    {statuses:[0,0,0,0,1,0]});
assert(mmi.fault);
assert.equal(mmi.s.memory[BASE.state+4*8],2,'denied observer write did not release assignment');
const display=runTask('LOAD CR7, CR6, #4\n IADD DR2, DR0, #917\n DWRITE DR2, CR7, #7',
    {statuses:[0,0,0,0,1,0]});
assert.equal(display.fault,null);
assert.equal(display.s.memory[BASE.display+7],917);
assert.equal(display.s.memory[BASE.output+7],0,'observer output is not a command mailbox');

const f=fixture();
// Distinctive dead-stack data is deliberately preserved, never exposed/erased
// by a claim that cleanup clears the private continuation zone.
for(const name of ['thread0','thread1'])
    for(let i=f.layout.stackStart;i<f.layout.stackStart+12;i++)f.s.memory[BASE[name]+i]=0xabc000+i;
const roots=[f.installed.root0,f.installed.root1].map(p=>
    Array.from(f.s.memory.slice(p.base,p.base+p.a.words.length-p.a.cc)));
f.run(32000);assert.equal(f.fault,null);
assert.equal(f.trips.length,6);
for(let i=0;i<2;i++){
    const p=f.installed['root'+i];
    assert.deepEqual(Array.from(f.s.memory.slice(p.base,p.base+p.a.words.length-p.a.cc)),roots[i]);
    assert.equal(f.s.memory[p.base+p.a.words.length-p.a.cc+1],0,'active-task root row released');
    for(let j=f.layout.stackStart;j<f.layout.stackStart+12;j++)
        assert.equal(f.s.memory[BASE['thread'+i]+j],0xabc000+j,'dead stack retained privately');
}
const before=JSON.stringify(f.snapshot()),words=f.s.memory.slice();
const view=f.snapshot();view.tasks[0].status=99;view.events[0]=99;view.output[2]=99;
for(let i=0;i<10;i++)f.snapshot();
assert.equal(JSON.stringify(f.snapshot()),before,'observation is detached and read-only');
assert.deepEqual(f.s.memory,words);
// Native observer actually copies scheduler status to its separate display.
f.event(2);f.run(22000);assert.equal(f.fault,null);
assert(f.snapshot().observation.every(x=>x>=1&&x<=4));
assert.equal(f.snapshot().tasks[4].count,1);
console.log('PASS exhaustive restricted-profile state audit: homes, frames, root release, service gates and observer containment');
