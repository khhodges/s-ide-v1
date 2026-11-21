'use strict';
// Hostile-instruction probes for the isolated taxi fixture. Each probe makes one
// instruction the first thing every resident task body executes and lets the
// simulated machine, not the test, decide whether it is allowed.
//
// Instructions that name CR12-CR15 cannot be assembled, so those probes compile a
// legal placeholder and re-encode one register field in memory. A WORD directive
// is not a substitute: it carries only 27 payload bits and faults as inline data
// ("cannot be executed") whatever the register, which would make a denial test
// pass for the wrong reason.
const {fixture,SLOT}=require('./taxi_fixture');
const {compileSource}=require('../scripts/build_amoeba_flag');

const SHIFT={dst:19,src:15};
function patch(word,field,cr){
    const shift=SHIFT[field];
    return (((word&~(15<<shift))|(cr<<shift))>>>0);
}
const wrap=(lines,tail)=>s=>s.replace('method Run() {',`method Run() {\n${lines}\n${tail}`);

// The code word the compiler emits for one instruction.
function compiled(instruction){
    const a=compileSource(`abstraction ide.Probe {
capabilities { SELF E }
method Run() {
 ${instruction}
 RETURNAL #0
}
}`);
    return a.compiled.methods[0].code[0]>>>0;
}
// The same word with its source or destination register field re-encoded.
function reencoded(instruction,field,cr){return patch(compiled(instruction),field,cr);}

// Run `body` ahead of the native task code.
function body(text,options={}){
    const f=fixture({...options,transform:{task:wrap(text,' HALT')}});
    f.run(12000);
    return f;
}
// Run one instruction, re-encoded in memory with register `field` set to `cr`,
// as the first instruction of every resident task body.
function encoded(instruction,field,cr,options={}){
    const f=fixture({...options,transform:{task:wrap(' '+instruction,' HALT')}});
    for(let i=0;i<6;i++){
        const p=f.installed['task'+i],at=p.base+p.a.words[1];
        f.s.memory[at]=patch(f.s.memory[at]>>>0,field,cr);
    }
    f.run(12000);
    return f;
}
// Abstraction that was executing when the machine faulted.
function where(f){
    const slot=f.s.cr[14].word0&65535;
    if(slot===SLOT.queue)return 'ide.TaxiQueue';
    if(slot===SLOT.root0||slot===SLOT.root1)return `ide.TaxiAmoeba (taxi ${slot-SLOT.root0})`;
    if(slot>=SLOT.gate&&slot<SLOT.gate+6)return `ide.TaxiPassengerGate${slot-SLOT.gate}`;
    if(slot>=SLOT.task&&slot<SLOT.task+6)return `ide.EventPassenger (task ${slot-SLOT.task})`;
    return `Namespace slot ${slot}`;
}
// Fault detail without the simulator's generic prose about trap provenance.
function describe(fault,at){
    if(!fault)return 'no fault';
    const message=String(fault.message||fault.reason||JSON.stringify(fault));
    const reason=/^HardFault: executed trap/.test(message)?'HARDFAULT instruction executed':
        message.replace(/\s+/g,' ').split(/\. /)[0];
    return `${fault.type||'FAULT'}: ${reason}${at?` (in ${at})`:''}`;
}
module.exports={compiled,reencoded,body,encoded,where,describe};
