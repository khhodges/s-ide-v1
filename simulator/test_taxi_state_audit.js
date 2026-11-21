'use strict';
const assert=require('node:assert/strict');
const {fixture,BASE,SLOT}=require('./taxi_fixture');
const Probe=require('./taxi_probe');
const runTask=Probe.body;
// A denial counts only when the machine raises the expected fault in the expected
// place. A probe that faults for an unrelated reason proves nothing about the
// access it names.
function denied(label,f,type,where){
    assert(f.fault,`${label}: expected ${type} but the machine continued`);
    assert.equal(f.fault.type,type,`${label}: ${f.fault.type} ${f.fault.message}`);
    if(where)assert.equal(Probe.where(f),where,`${label}: faulted in the wrong abstraction`);
    assert.equal(f.snapshot().tasks.filter(t=>t.trips>0).length,0,`${label}: a faulting trip must not complete`);
}
function allowed(label,f){
    assert.equal(f.fault,null,`${label}: ${JSON.stringify(f.fault)}`);
    assert(f.s.halted,label);
}

// The in-memory re-encoding used for CR12-CR15 probes reproduces the compiler's own
// bytes wherever the compiler can assemble the register, so the field layout is not
// an assumption.
for(const [op,field,legal,reference] of [
    ['DREAD DR2, CR7, #17','src',5,'DREAD DR2, CR5, #17'],
    ['DWRITE DR2, CR7, #17','src',5,'DWRITE DR2, CR5, #17'],
    ['LOAD CR1, CR6, #1','src',5,'LOAD CR1, CR5, #1'],
    ['LOAD CR1, CR6, #1','dst',2,'LOAD CR2, CR6, #1'],
    ['SAVE CR1, CR7, #1','src',5,'SAVE CR1, CR5, #1'],
    ['SAVE CR1, CR7, #1','dst',2,'SAVE CR2, CR7, #1'],
])assert.equal(Probe.reencoded(op,field,legal),Probe.compiled(reference),`${op}: ${field} field`);
// Positive controls: the re-encoded instruction really executes when it is legal.
allowed('re-encoded DREAD through CR5',Probe.encoded('DREAD DR2, CR7, #17','src',5));
allowed('re-encoded DWRITE through CR5',Probe.encoded('DWRITE DR2, CR7, #17','src',5));

// CR12 (Thread identity), CR13 (Namespace context) and CR15 (reserved) cannot be
// named as a data source, C-list or destination by a passenger.
for(const cr of [12,13,15]){
    for(const op of ['DREAD','DWRITE'])
        denied(`${op} through CR${cr}`,Probe.encoded(`${op} DR2, CR7, #17`,'src',cr),'PRIV_REG');
    denied(`LOAD through CR${cr}`,Probe.encoded('LOAD CR1, CR6, #1','src',cr),'PRIV_REG');
    denied(`LOAD into CR${cr}`,Probe.encoded('LOAD CR1, CR6, #1','dst',cr),'PRIV_REG');
    denied(`SAVE of CR${cr}`,Probe.encoded('SAVE CR1, CR7, #1','dst',cr),'PERM_L');
}
// SAVE has its own checks: the Thread GT carries no S permission and CR13/CR15 are null.
denied('SAVE through CR12 into the Thread homes',Probe.encoded('SAVE CR1, CR7, #1','src',12),'PERMISSION');
for(const cr of [13,15])
    denied(`SAVE through null CR${cr}`,Probe.encoded('SAVE CR1, CR7, #1','src',cr),'NULL_CAP');

// CR6 (the task's own Enter identity) and CR14 (its code view) are written only by the
// machine's CALL and RETURN. A passenger can neither load into them nor use CR14 as
// the source of a capability load.
denied('LOAD into CR6',runTask('LOAD CR6, CR6, #1'),'PRIV_REG','ide.EventPassenger (task 0)');
denied('LOAD into CR14',Probe.encoded('LOAD CR1, CR6, #1','dst',14),'PRIV_REG','ide.EventPassenger (task 0)');
denied('LOAD through CR14',Probe.encoded('LOAD CR1, CR6, #1','src',14),'PRIV_REG','ide.EventPassenger (task 0)');

// CR5 is the one data register that survives RETURN. A passenger may load another of its
// own capabilities into it (an ordinary register) and return keeping every register; the
// root's cleanup writes through CR5, so the machine stops at that capability's own rights
// and bounds. The taxi stays busy, its task stays assigned and nobody inherits the window.
function keepingCR5(lines){
    const f=fixture({transform:{task:source=>{
        assert(source.includes('    RETURNAL #0'),'the task source ends with the expected RETURN');
        return source.replace('    RETURNAL #0',`${lines}\n    IADD DR1, DR0, #0\n    RETURNAL #4095`);
    }}});
    f.run(40000);
    return f;
}
for(const [label,lines,type] of [
    ['NULL','LOAD CR5, NULL','NULL_CAP'],
    ['its private state','LOAD CR5, CR6, #1','RANGE'],
    ['the device output block','LOAD CR5, CR6, #4','RANGE'],
    ['the read-only device events','LOAD CR5, CR6, #3','PERMISSION'],
    ['the queue gate','LOAD CR5, CR6, #2','PERMISSION'],
]){
    const f=keepingCR5(lines);
    denied(`return keeping CR5 = ${label}`,f,type,'ide.TaxiAmoeba (taxi 0)');
    assert.equal(f.trips.length,1,`CR5 = ${label}: no further passenger started`);
    assert.equal(f.s.memory[BASE.state],2,`CR5 = ${label}: the task stays assigned`);
    assert.equal(f.s.memory[BASE.state+5],1,`CR5 = ${label}: the taxi stays busy`);
}

// The cached CR5 heap view, not the enclosing Thread object, bounds data access.
for(const offset of [354,478,482,493])for(const op of ['DREAD','DWRITE'])
    denied(`${op} heap escape ${offset}`,runTask(`${op} DR2, CR5, #${offset}`),'RANGE');
// The index register is part of the checked address, so it cannot step outside
// the cached heap view either; in-range indexed access stays legal.
for(const index of [354,478,482,493])for(const op of ['DREAD','DWRITE'])
    denied(`${op} indexed heap escape ${index}`,
        runTask(`IADD DR3, DR0, #${index}\n ${op} DR2, CR5, #0, DR3`),'RANGE');
for(const op of ['DREAD','DWRITE']){
    denied(`${op} negative index`,runTask(`ISUB DR3, DR0, #1\n ${op} DR2, CR5, #0, DR3`),'BOUNDS');
    denied(`${op} index plus offset`,runTask(`IADD DR3, DR0, #300\n ${op} DR2, CR5, #100, DR3`),'RANGE');
}
for(const text of ['IADD DR3, DR0, #353\n DREAD DR2, CR5, #0, DR3',
    'IADD DR3, DR0, #177\n DWRITE DR2, CR5, #176, DR3'])allowed(text,runTask(text));

// Reading the passenger's own code is intentional (CR14 is X-only, DREAD is the
// documented exception); writing it, or extracting capability rows as data, is not.
allowed('DREAD of own code through CR14',Probe.encoded('DREAD DR2, CR7, #0','src',14));
denied('DWRITE of own code through CR14',Probe.encoded('DWRITE DR2, CR7, #0','src',14),'PERMISSION');
denied('DREAD of the C-list through CR6',runTask('DREAD DR2, CR6, #0'),'PERMISSION');
denied('DWRITE of the C-list through CR6',runTask('DWRITE DR2, CR6, #0'),'PERMISSION');
denied('LOAD past the last C-list row',runTask('LOAD CR7, CR6, #6'),'BOUNDS');

// A passenger holds only its own gate. Root-only operations fault inside the gate;
// a method the gate does not expose cannot even be dispatched.
for(const method of [0,2,3])
    denied(`passenger invokes root queue method ${method}`,
        runTask(`CALL CR6[ide.ReadyQueue], #${method}`),'INVALID_OP','ide.TaxiPassengerGate0');
denied('passenger invokes a queue method the gate does not expose',
    runTask('CALL CR6[ide.ReadyQueue], #5'),'BOUNDS','ide.EventPassenger (task 0)');
denied('gate cannot register another passenger',
    runTask('IADD DR2, DR0, #1\n CALL CR6[ide.ReadyQueue], #1'),'INVALID_OP','ide.TaxiPassengerGate0');
denied('TOD has no command signal authority',
    runTask('IADD DR3, DR0, #4\n CALL CR6[ide.ReadyQueue], #4'),'INVALID_OP','ide.TaxiPassengerGate0');
allowed('Button owns signal event 4',
    runTask('IADD DR3, DR0, #4\n CALL CR6[ide.ReadyQueue], #4',{statuses:[0,1,0,0,0,0]}));

// Select only MMI, then exercise its exact read-only scheduler binding.
const mmi=runTask('LOAD CR7, CR6, #5\n DWRITE DR0, CR7, #0',
    {statuses:[0,0,0,0,1,0]});
denied('MMI write through the read-only scheduler view',mmi,'PERMISSION');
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
