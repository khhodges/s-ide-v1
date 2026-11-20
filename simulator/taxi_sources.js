'use strict';
// Fixed six-passenger, two-taxi resident demonstration. All queue, task and
// cleanup operations below compile to ordinary native instructions.
const COUNT=6, STRIDE=8;
// Record: status, priority, event, observed generation, trips, busy, reserved, reserved.
// status: 0 unused, 1 ready, 2 assigned, 3 waiting, 4 complete.
function queueSource() { return `abstraction ide.TaxiQueue {
capabilities { SELF E, ide.QueueState RW, ide.DeviceEvents RW, ide.Passenger0 E, ide.Passenger1 E, ide.Passenger2 E, ide.Passenger3 E, ide.Passenger4 E, ide.Passenger5 E }
method Claim() {
    LOAD CR7, CR6, #1
    IADD DR2, DR0, #${COUNT}
    IADD DR6, DR0, #0
    IADD DR7, DR0, #0
    IADD DR8, DR0, #0
    IADD DR11, DR0, #0
claim_scan:
    DREAD DR9, CR7, #0, DR7
    MCMP DR9, #1
    BRANCHNE claim_next
    DREAD DR9, CR7, #1, DR7
    MCMP DR2, #${COUNT}
    BRANCHEQ claim_best
    MCMP DR9, DR8
    BRANCHLO claim_next
    BRANCHHI claim_best
    DREAD DR10, CR7, #6, DR7
    MCMP DR10, DR11
    BRANCHHS claim_next
claim_best:
    IADD DR2, DR6, #0
    IADD DR8, DR9, #0
    DREAD DR11, CR7, #6, DR7
claim_next:
    IADD DR7, DR7, #${STRIDE}
    IADD DR6, DR6, #1
    MCMP DR6, #${COUNT}
    BRANCHLO claim_scan
    MCMP DR2, #${COUNT}
    BRANCHEQ claim_empty
    IADD DR7, DR2, DR2
    IADD DR7, DR7, DR7
    IADD DR7, DR7, DR7
    IADD DR9, DR0, #2
    DWRITE DR9, CR7, #0, DR7
    IADD DR9, DR0, #1
    DWRITE DR9, CR7, #5, DR7
    DWRITE DR0, CR7, #2, DR7
    IADD DR5, DR2, #3
    LOAD CR1, CR6, DR5
    IADD DR1, DR0, #0
    RETURNAL #2
claim_empty:
    LOAD CR1, NULL
    IADD DR1, DR0, #1
    RETURNAL #2
}
method Wait() {
    MCMP DR2, #${COUNT}
    BRANCHHS invalid
    MCMP DR3, #1
    BRANCHLO invalid
    MCMP DR3, #6
    BRANCHHI invalid
    IADD DR5, DR2, #3
    LOAD CR8, CR6, DR5
    TPERM CR8, EXACT, CR1
    BRANCHNE invalid
    LOAD CR7, CR6, #1
    IADD DR7, DR2, DR2
    IADD DR7, DR7, DR7
    IADD DR7, DR7, DR7
    DREAD DR8, CR7, #0, DR7
    MCMP DR8, #2
    BRANCHNE invalid
    DWRITE DR3, CR7, #2, DR7
    DWRITE DR4, CR7, #3, DR7
    IADD DR1, DR0, #0
    RETURNAL #0
invalid:
    HARDFAULT "Taxi wait requires assigned SELF and a valid event"
}
method Finish() {
    MCMP DR2, #${COUNT}
    BRANCHHS finish_bad
    LOAD CR7, CR6, #1
    IADD DR7, DR2, DR2
    IADD DR7, DR7, DR7
    IADD DR7, DR7, DR7
    DREAD DR8, CR7, #0, DR7
    MCMP DR8, #2
    BRANCHNE finish_bad
    DREAD DR8, CR7, #4, DR7
    IADD DR8, DR8, #1
    DWRITE DR8, CR7, #4, DR7
    DWRITE DR0, CR7, #5, DR7
    DREAD DR8, CR7, #2, DR7
    MCMP DR8, #0
    BRANCHEQ finish_done
    IADD DR8, DR0, #3
    BRANCH finish_publish
finish_done:
    IADD DR8, DR0, #4
finish_publish:
    DWRITE DR8, CR7, #0, DR7
    IADD DR1, DR0, #0
    RETURNAL #0
finish_bad:
    HARDFAULT "Taxi finish requires an assigned trip"
}
method Poll() {
    LOAD CR7, CR6, #1
    LOAD CR8, CR6, #2
    IADD DR6, DR0, #0
    IADD DR7, DR0, #0
poll_loop:
    DREAD DR8, CR7, #0, DR7
    MCMP DR8, #3
    BRANCHNE poll_next
    DREAD DR8, CR7, #2, DR7
    DREAD DR9, CR8, #0, DR8
    DREAD DR10, CR7, #3, DR7
    MCMP DR9, DR10
    BRANCHEQ poll_next
    DREAD DR10, CR7, #60
    IADD DR10, DR10, #1
    MCMP DR10, #0
    BRANCHEQ poll_exhausted
    DWRITE DR10, CR7, #60
    DWRITE DR10, CR7, #6, DR7
    IADD DR8, DR0, #1
    DWRITE DR8, CR7, #0, DR7
poll_next:
    IADD DR7, DR7, #${STRIDE}
    IADD DR6, DR6, #1
    MCMP DR6, #${COUNT}
    BRANCHLO poll_loop
    IADD DR1, DR0, #0
    RETURNAL #0
poll_exhausted:
    HARDFAULT "Taxi queue publication sequence exhausted"
}
method Signal() {
    MCMP DR3, #4
    BRANCHEQ signal_ok
    MCMP DR3, #6
    BRANCHNE signal_bad
signal_ok:
    LOAD CR7, CR6, #2
    DREAD DR4, CR7, #0, DR3
    IADD DR4, DR4, #1
    MCMP DR4, #0
    BRANCHEQ signal_bad
    DWRITE DR4, CR7, #0, DR3
    IADD DR1, DR0, #0
    RETURNAL #0
signal_bad:
    HARDFAULT "Taxi signal event or generation invalid"
}
method Submit() {
    MCMP DR2, #${COUNT}
    BRANCHHS submit_unknown
    IADD DR5, DR2, #3
    LOAD CR8, CR6, DR5
    TPERM CR8, EXACT, CR1
    BRANCHNE submit_unknown
    LOAD CR7, CR6, #1
    IADD DR6, DR0, #0
    IADD DR7, DR0, #0
    IADD DR8, DR0, #0
submit_count:
    DREAD DR9, CR7, #0, DR7
    MCMP DR9, #1
    BRANCHNE submit_next
    IADD DR8, DR8, #1
submit_next:
    IADD DR6, DR6, #1
    IADD DR7, DR7, #${STRIDE}
    MCMP DR6, #${COUNT}
    BRANCHLO submit_count
    MCMP DR8, #${COUNT}
    BRANCHEQ submit_full
    IADD DR7, DR2, DR2
    IADD DR7, DR7, DR7
    IADD DR7, DR7, DR7
    DREAD DR8, CR7, #0, DR7
    MCMP DR8, #0
    BRANCHEQ submit_ok
    MCMP DR8, #4
    BRANCHNE submit_duplicate
submit_ok:
    DREAD DR8, CR7, #60
    IADD DR8, DR8, #1
    MCMP DR8, #0
    BRANCHEQ submit_unknown
    DWRITE DR8, CR7, #60
    DWRITE DR8, CR7, #6, DR7
    IADD DR8, DR0, #1
    DWRITE DR8, CR7, #0, DR7
    IADD DR1, DR0, #0
    RETURNAL #0
submit_full:
    IADD DR1, DR0, #2
    RETURNAL #0
submit_duplicate:
    IADD DR1, DR0, #3
    RETURNAL #0
submit_unknown:
    HARDFAULT "Taxi submit identity or generation invalid"
}
}`; }

function cleanup(heapWords,label) {
    return `IADD DR10, DR0, #0
clean_${label}:
    DWRITE DR0, CR5, #0, DR10
    IADD DR10, DR10, #1
    MCMP DR10, #${heapWords}
    BRANCHLO clean_${label}
${[0,1,2,3,4,7,8,9,10,11].map(r=>`    LOAD CR${r}, NULL`).join('\n')}
${Array.from({length:15},(_,i)=>`    IADD DR${i+1}, DR0, #0`).join('\n')}
    MCMP DR0, #0`;
}
function rootSource(heapWords) { return `abstraction ide.TaxiAmoeba {
capabilities { SELF E, ide.ActiveTask E, ide.ReadyQueue E, ide.PrivateList LS, ide.RootState RW, ide.OtherTaxi }
method Start() {
next_trip:
    CALL CR6[ide.ReadyQueue], #3
    CALL CR6[ide.ReadyQueue], #0
    MCMP DR1, #1
    BRANCHEQ idle
    MCMP DR1, #0
    BRANCHNE root_bad
    LOAD CR7, CR6, #3
    SAVE CR1, CR7, #1
    LOAD CR7, CR6, #4
    DWRITE DR2, CR7, #0
    IADD DR3, DR0, #1
    DWRITE DR3, CR7, #1
    ${cleanup(heapWords,'before')}
    CALL CR6[ide.ActiveTask], #0
    MCMP DR1, #0
    BRANCHNE root_bad
    ${cleanup(heapWords,'after')}
    LOAD CR7, CR6, #3
    LOAD CR1, NULL
    SAVE CR1, CR7, #1
    LOAD CR7, CR6, #4
    DREAD DR2, CR7, #0
    CALL CR6[ide.ReadyQueue], #2
    MCMP DR1, #0
    BRANCHNE root_bad
    LOAD CR7, CR6, #4
    DWRITE DR0, CR7, #1
idle:
    LOAD CR2, CR6, #5
    CHANGE CR2
    BRANCH next_trip
root_bad:
    HARDFAULT "Taxi task or queue returned an error"
}
}`; }

// Same code and API for all six task instances. Each owns a private state
// binding selected exclusively by its active E/CR6 context.
function taskSource() { return `abstraction ide.EventPassenger {
capabilities { SELF E, ide.OwnState RW, ide.ReadyQueue E, ide.DeviceEvents R, ide.DeviceOutput RW, ide.SchedulerView R }
method Run() {
    LOAD CR7, CR6, #1
    DREAD DR2, CR7, #0
    DREAD DR3, CR7, #1
    DREAD DR4, CR7, #2
    LOAD CR8, CR6, #3
    DREAD DR5, CR8, #0, DR3
    MCMP DR5, DR4
    BRANCHEQ wait
    DWRITE DR5, CR7, #2
    DREAD DR6, CR7, #3
    IADD DR6, DR6, #1
    DWRITE DR6, CR7, #3
    LOAD CR9, CR6, #4
    DWRITE DR6, CR9, #0, DR2
    MCMP DR2, #1
    BRANCHEQ button
    MCMP DR2, #2
    BRANCHEQ led
    MCMP DR2, #3
    BRANCHEQ receive
    MCMP DR2, #5
    BRANCHEQ transmit
    MCMP DR2, #4
    BRANCHEQ observe
    BRANCH wait
observe:
    LOAD CR10, CR6, #5
    IADD DR10, DR0, #0
    IADD DR11, DR0, #0
observe_loop:
    DREAD DR12, CR10, #0, DR11
    DWRITE DR12, CR9, #12, DR10
    IADD DR10, DR10, #1
    IADD DR11, DR11, #${STRIDE}
    MCMP DR10, #${COUNT}
    BRANCHLO observe_loop
    BRANCH wait
button:
    DREAD DR6, CR9, #2
    MCMP DR6, #0
    BRANCHEQ button_on
    IADD DR6, DR0, #0
    BRANCH button_set
button_on:
    IADD DR6, DR0, #1
button_set:
    DWRITE DR6, CR9, #7
    IADD DR3, DR0, #4
    CALL CR6[ide.ReadyQueue], #4
    BRANCH wait
receive:
    DREAD DR6, CR8, #8
    DWRITE DR6, CR9, #7
    IADD DR3, DR0, #4
    CALL CR6[ide.ReadyQueue], #4
    BRANCH wait
led:
    DREAD DR6, CR9, #7
    DWRITE DR6, CR9, #2
    IADD DR3, DR0, #6
    CALL CR6[ide.ReadyQueue], #4
    BRANCH wait
transmit:
    DREAD DR10, CR8, #5
    DREAD DR6, CR8, #9
    MCMP DR6, #0
    BRANCHEQ tx_wait
    DREAD DR6, CR9, #10
    IADD DR6, DR6, #1
    DWRITE DR6, CR9, #10
    DREAD DR6, CR9, #2
    DWRITE DR6, CR9, #11
    IADD DR3, DR0, #6
    DWRITE DR3, CR7, #1
    DREAD DR4, CR8, #6
    DWRITE DR4, CR7, #2
    BRANCH wait
tx_wait:
    IADD DR3, DR0, #5
    DWRITE DR3, CR7, #1
    DWRITE DR10, CR7, #2
wait:
    LOAD CR7, CR6, #1
    DREAD DR2, CR7, #0
    DREAD DR3, CR7, #1
    DREAD DR4, CR7, #2
    LOAD CR1, CR6, #0
    CALL CR6[ide.ReadyQueue], #1
    IADD DR1, DR0, #0
    RETURNAL #0
}
}`; }
// Passenger-facing entry points deliberately omit Claim/Finish/Poll/Submit.
// Each instance is bound to exactly one passenger SELF and signal event.
function gateSource(id) {
    const signal=[0,4,6,4,0,0][id];
    return `abstraction ide.TaxiPassengerGate${id} {
capabilities { SELF E, ide.Queue E, ide.Passenger E }
method Denied() { HARDFAULT "Root-only queue operation" }
method Wait() {
    MCMP DR2, #${id}
    BRANCHNE invalid_wait
    LOAD CR1, CR6, #2
    CALL CR6[ide.Queue], #1
    RETURNAL #0
invalid_wait:
    HARDFAULT "Wait belongs to another passenger"
}
method DeniedFinish() { HARDFAULT "Root-only queue operation" }
method DeniedPoll() { HARDFAULT "Root-only queue operation" }
method Signal() {
    MCMP DR3, #${signal}
    BRANCHNE invalid_signal
    ${signal ? 'CALL CR6[ide.Queue], #4\n    RETURNAL #0' : 'HARDFAULT "Passenger has no signal authority"'}
invalid_signal:
    HARDFAULT "Passenger has no authority for this event"
}
}`; }
function sources(heapWords) {
    return {queue:queueSource(),root:rootSource(heapWords),task:taskSource(),
        ...Object.fromEntries(Array.from({length:COUNT},(_,i)=>['gate'+i,gateSource(i)]))};
}
module.exports={COUNT,STRIDE,queueSource,rootSource,taskSource,cleanup,gateSource,sources};
