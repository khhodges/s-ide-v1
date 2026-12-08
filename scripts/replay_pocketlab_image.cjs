'use strict';
// Bounded exact-image diagnosis: no provisioning, patching, grants or repairs.
const fs=require('node:fs');
const crypto=require('node:crypto');
const assert=require('node:assert/strict');
const Simulator=require('../simulator/simulator');
const directory='generated-artifacts/pocketlab';
const record=JSON.parse(fs.readFileSync(directory+'/private-simulation.json','utf8'));
const bytes=Buffer.alloc(record.words.length*4);
record.words.forEach((word,i)=>bytes.writeUInt32LE(word,i*4));
assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),record.imageHash);
// Exactly the existing DesignSimulation.create bootstrap path. This root is
// the simulated boot mechanism, not a replacement grant for an application.
const sim=Simulator.fromAscendingNamespaceImage(new Uint32Array(record.words),{
    word0:0x02000001,word1:0,word2:record.slotCount*4-1,word3:0,m:1});
const thread=sim.readNSEntry(2);
sim.configureBootFaultEntry({
    root:{...sim.cr[15]},
    threadGT:sim.createGT(sim.parseNSWord1(thread.word1_limit).gtSeq,2,{},1),
    imageIdentity:record.imageHash});
sim.beginBoot({clearNonBootThreads:true,freshThreadSlots:[]});
const recent=[];
let steps=0,returns=0;
while(steps<500000&&!sim.halted&&!sim.faultLog.length){
    recent.push({bootStep:sim.bootStep,pc:sim.pc,slot:sim.cr[14].word0&65535});
    if(recent.length>12)recent.shift();
    if(sim.bootStep<3)sim._bootStep();
    else {
        const s=sim.step();
        if(s?.instr?.opcode===3)returns++;
    }
    steps++;
    if(!(steps%256))sim.output='';
}
const Values=require('../simulator/pocket-values');
const Codec=require('../scripts/r1_value_codec');
const savedReview=JSON.parse(fs.readFileSync(directory+'/saved-review.json','utf8'));
const callerRanges=(savedReview.bindingReport.lists.find(l=>l.slot===3)?.tuples?.ranges)||[];
const rangeByName=new Map(callerRanges.map(r=>[r.name,r.offset]));
const heapBase=sim.cr[5].word1;
const expectedValues=['125.5','3','10','386.5','376.5','193.25','-10'];
const namedValues={};
let valuesMatch=callerRanges.length>0;
for(const [i,expected] of expectedValues.entries()){
    const offset=rangeByName.get('pv'+i);
    const actual=offset==null?null:Array.from(sim.memory.slice(heapBase+offset,heapBase+offset+2));
    const want=Values.literal(expected);
    const match=Boolean(actual&&actual[0]===want[0]&&actual[1]===want[1]);
    namedValues['pv'+i]={offset,actual,expected:want,expectedDecimal:expected,match};
    if(!match)valuesMatch=false;
}
let displayText=null;
try {
    let text='';
    for(let reg=2;reg<=6;reg+=2)text+=Codec.decode(Array.from(sim.dr.slice(reg,reg+2)),4).value;
    displayText=text;
} catch(_) {}
const displayMatch=displayText==='386.5'&&sim.dr[8]===5;
const arithmeticCompleted=Boolean(returns===6&&sim.dr[1]===0&&valuesMatch&&displayMatch);
const cleanBootExit=Boolean(sim.halted&&!sim.faultLog.length);
const simulationPassed=Boolean(arithmeticCompleted&&cleanBootExit);
const result={
    imageHash:record.imageHash,sourceFingerprint:record.sourceFingerprint,
    unchangedImage:true,steps,returns,halted:sim.halted,
    dr1:sim.dr[1],dr8:sim.dr[8],displayText,displayMatch,valuesMatch,namedValues,
    arithmeticCompleted,cleanBootExit,
    firstFault:sim.faultLog[0]||null,recent,
    simulationPassed,qualified:false,hardwareTested:false,fpgaImageReleased:false};
if(simulationPassed){
    result.reason='Private simulation completed cleanly with exact named values and Display text 386.5. Physical FPGA qualification remains separate.';
}else if(arithmeticCompleted&&result.firstFault?.type==='STACK_UNDERFLOW'){
    result.reason='Heap binding cleared the entry trap: all six native calculator calls, all seven CR5 named values, DR1=0 and Display text 386.5 passed. Execution then hit STACK_UNDERFLOW when boot-entry example.PocketV1 returned past the root sentinel frame (startup/return flow remains to be qualified).';
}else if(!result.firstFault){
    result.reason='Stopped without fault, but named-value or Display checks did not match.';
}
fs.writeFileSync(directory+'/qualification.json',JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({imageHash:result.imageHash,steps,returns,halted:sim.halted,
    dr1:sim.dr[1],displayText,displayMatch,valuesMatch,arithmeticCompleted,cleanBootExit,
    simulationPassed,
    firstFault:result.firstFault&&{type:result.firstFault.type,
        slot:result.firstFault.faultingAbstractionSlot,pc:result.firstFault.pc,
        word:result.firstFault.faultRawWord},hardwareTested:false,
    fpgaImageReleased:false},null,2));
process.exitCode=arithmeticCompleted?0:2;
