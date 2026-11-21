'use strict';
const assert=require('node:assert/strict');
const {fixture,BASE,SLOT}=require('./taxi_fixture');
const Probe=require('./taxi_probe');
function settle(f,n=26000){f.run(n);assert.equal(f.fault,null,JSON.stringify(f.fault));}
function root(body){return `abstraction ide.TaxiAmoeba {
capabilities { SELF E, ide.ActiveTask E, ide.ReadyQueue E, ide.PrivateList LS, ide.RootState RW, ide.OtherTaxi }
method Start() {
${body}
}
}`;}
function queueTrial(body,options={}){
    const f=fixture({...options,transform:{root:()=>root(body)}});
    f.run(3000);assert.equal(f.fault,null,JSON.stringify(f.fault));assert(f.s.halted);
    return f;
}
// Full native trip lifecycle, priority and initial FIFO ties.
const f=fixture();
settle(f);
assert.deepEqual(f.trips.map(t=>t.task),[0,1,2,3,4,5]);
assert.deepEqual(f.trips.map(t=>t.thread),[0,1,0,1,0,1]);
assert(f.snapshot().tasks.every(t=>t.status===3&&!t.busy));
const initialTrips=f.trips.length;settle(f,2000);
assert.equal(f.trips.length,initialTrips,'empty ready queue does not invent work');
f.event(3,1);settle(f);
assert.equal(f.snapshot().output[2],1,'native RX -> LED command');
assert.equal(f.snapshot().acknowledgements,0,'TX waits while not ready');
assert.equal(f.snapshot().tasks[5].event,5,'TX waits for external readiness');
assert(f.snapshot().taxis.every(t=>!t.busy),'backpressure releases both taxis');
f.event(5,1);settle(f,15000);
assert.equal(f.snapshot().acknowledgements,1);
assert.equal(f.snapshot().ackLed,1);
f.event(3,0);settle(f);
assert.equal(f.snapshot().output[2],0);
assert.equal(f.snapshot().ackLed,0);
assert.equal(f.snapshot().acknowledgements,2);
f.event(1);f.event(2);settle(f,30000);
assert.equal(f.snapshot().tasks[0].count,1,'TOD advances private state');
assert.equal(f.snapshot().tasks[4].count,1,'MMI processes human event natively');
// Deliver at a known native root boundary, not a timing-dependent CPU budget.
const migrate=fixture();settle(migrate);
for(const taxi of [0,1]){
    let reached=false;
    for(let i=0;i<5000;i++){
        if((migrate.s.cr[14].word0&65535)===SLOT.root0+taxi &&
            migrate.s.pc===migrate.programs.root.words[1]-1){reached=true;break;}
        migrate.step();
    }
    assert(reached);
    const before=migrate.trips.length;migrate.event(3,taxi);
    settle(migrate);
    assert(migrate.trips.slice(before).some(t=>t.task===3&&t.thread===taxi),
        'same instance reenters the chosen available Thread without migrating its stack');
}
console.log('PASS native priority/FIFO, two taxis, RX/LED/ACK, TX backpressure, TOD and MMI');

// Same-priority later publication order, not fixed task-index order.
const fifo=fixture({priorities:[1,1,1,1,1,1]});settle(fifo);
fifo.event(3,1);settle(fifo,600); // Poll makes task3 ready; no trip yet.
fifo.event(1);settle(fifo,25000);
const later=fifo.trips.slice(6).map(t=>t.task);
assert(later.indexOf(3)<later.indexOf(0),'earlier ready publication wins equal priority');
// With every task ready at once, equal priorities follow publication sequence,
// not task index: sequence 1..6 belongs to tasks 1,2,0,5,4,3.
const reversed=fixture({priorities:[1,1,1,1,1,1],order:[3,1,2,6,5,4]});settle(reversed);
assert.deepEqual(reversed.trips.map(t=>t.task),[1,2,0,5,4,3],'FIFO ties follow publication sequence');
assert.deepEqual(reversed.trips.map(t=>t.thread),[0,1,0,1,0,1]);
// A higher priority overtakes an older lower-priority publication.
const overtake=fixture({priorities:[1,1,1,1,1,3],order:[1,2,3,4,5,6]});settle(overtake);
assert.deepEqual(overtake.trips.map(t=>t.task),[5,0,1,2,3,4],'priority outranks publication age');

// Dirty every task-visible scratch word and keep all current CRs on RETURN:
// root cleanup, not RETURN's normal mask, must remove the remnants.
const dirty=fixture({transform:{task:s=>s.replace('    RETURNAL #0',`
    LOAD CR7, CR6, #1
${[0,1,2,3,4,8,9,10,11].map(r=>`    LOAD CR${r}, CR6, #1`).join('\n')}
    IADD DR10, DR0, #0
dirty_loop:
    IADD DR11, DR10, #733
    DWRITE DR11, CR5, #0, DR10
    IADD DR10, DR10, #1
    MCMP DR10, #354
    BRANCHLO dirty_loop
${Array.from({length:14},(_,i)=>`    IADD DR${i+2}, DR0, #${811+i}`).join('\n')}
    IADD DR1, DR0, #0
    RETURNAL #4095`)}});
settle(dirty,50000);
assert.equal(dirty.trips.length,6);
assert(dirty.snapshot().tasks.every(t=>t.status===3));
console.log('PASS all transient DRs/CR descriptors/heap reset despite keep-all RETURN');

// Access denial uses native instructions, never host-side capability checks. Each
// probe must fail with the fault that names the denied access: a task that faults
// for any other reason has not shown the access is protected. CR12/CR13/CR15 cannot
// be assembled, so those probes re-encode a real DREAD (a WORD directive would only
// fault as inline data, whatever register it appears to name).
for(const [label,run,type]of [
    ['Thread private homes through CR12',()=>Probe.encoded('DREAD DR2, CR7, #500','src',12),'PRIV_REG'],
    ['Thread stack outside bounded heap',()=>Probe.body('DREAD DR2, CR5, #354'),'RANGE'],
    ['Namespace context through CR13',()=>Probe.encoded('DREAD DR2, CR7, #0','src',13),'PRIV_REG'],
    ['reserved CR15',()=>Probe.encoded('DREAD DR2, CR7, #0','src',15),'PRIV_REG'],
    ['read-only scheduler view',()=>Probe.body('LOAD CR7, CR6, #5\n DWRITE DR0, CR7, #0',
        {statuses:[0,0,0,0,1,0]}),'PERMISSION'],
]){
    const t=run();assert(t.fault,label);
    assert.equal(t.fault.type,type,`${label}: ${t.fault.type} ${t.fault.message}`);
    assert.equal(t.snapshot().tasks.filter(x=>x.trips>0).length,0,'fault must not complete trip');
}
console.log('PASS native denial of protected memory and read-only observer writes');

// Event arrival at each of the critical sleep/return/cleanup boundaries.
for(const target of ['before_wait','inside_wait','after_return','inside_cleanup']){
    const t=fixture();let fired=false;
    for(let i=0;i<30000&&!t.fault;i++){
        const slot=t.s.cr[14].word0&65535,pc=t.s.pc;
        const w=t.s.memory[t.s.cr[14].word1+1+pc]>>>0;
        const name=target==='before_wait'?slot===SLOT.task&&(w>>>27)===2:
            target==='inside_wait'?slot===SLOT.queue&&
                pc===t.programs.queue.words[2]-1:
            target==='after_return'?slot===SLOT.root0&&t.trips.length===1&&
                t.s.memory[BASE.state+2]===1:
            slot===SLOT.root0&&t.trips.length===1&&(w>>>27)===17&&
                ((w>>>15)&15)===5;
        if(!fired&&name){t.event(1);fired=true;}
        t.step();
    }
    assert(fired,target);assert.equal(t.fault,null,JSON.stringify(t.fault));
    assert.equal(t.snapshot().tasks[0].count,1,target+' must not lose wake');
    assert.equal(t.trips.filter(x=>x.task===0).length,2,target+' wakes exactly once');
}
console.log('PASS device arrival before/during registration and return/cleanup');

// Exact native root fault cuts do not publish a clean taxi or finished task.
for(const cut of [0,177,353]){
    const t=fixture({transform:{root:s=>s.replace('clean_after:',`clean_after:
    MCMP DR10, #${cut}
    BRANCHNE keep_cleaning
    HARDFAULT "injected taxi cleanup cut"
keep_cleaning:`)}});
    t.run(15000);assert(t.fault,`cut ${cut}: injected fault did not stop the root`);
    assert.equal(Probe.where(t),'ide.TaxiAmoeba (taxi 0)','the injected fault belongs to the cleanup loop');
    assert.equal(t.snapshot().tasks[0].status,2);
    assert.equal(t.snapshot().tasks[0].trips,0);
    assert.equal(t.snapshot().taxis[0].busy,1);
}
console.log('PASS cleanup fault cuts never release or redispatch the taxi');

let t=queueTrial(`CALL CR6[ide.ReadyQueue], #0\n HALT`,{statuses:[3,3,3,3,3,3]});
assert.equal(t.s.dr[1],1,'EMPTY');assert.equal(t.s.cr[1].word0,0);
// Supply a provisioned task E GT via the root private list only in this
// isolated queue API probe; no host manufactures runtime queue operations.
const submit=`LOAD CR7, CR6, #3
 LOAD CR1, CR7, #0
 IADD DR2, DR0, #0
 CALL CR6[ide.ReadyQueue], #5
 HALT`;
// The root's SELF is not a registered passenger: hard fault, not a new grant.
t=fixture({transform:{root:()=>root(submit)}});t.run(3000);assert(t.fault);
assert.equal(Probe.where(t),'ide.TaxiQueue','the queue itself rejects the unregistered identity');
assert.equal(t.fault.type,'INVALID_OP');
// Native probes reuse the Claim result as the actual known passenger token.
const reSubmit=`CALL CR6[ide.ReadyQueue], #0
 CALL CR6[ide.ReadyQueue], #5
 HALT`;
t=queueTrial(reSubmit);assert.equal(t.s.dr[1],3,'duplicate assigned task rejected');
t=queueTrial(`LOAD CR1, CR6, #1
 IADD DR2, DR0, #0
 CALL CR6[ide.ReadyQueue], #5
 HALT`,{probeTask:0});
assert.equal(t.s.dr[1],2,'FULL');
console.log('PASS empty, duplicate, invalid identity and full queue outcomes');
