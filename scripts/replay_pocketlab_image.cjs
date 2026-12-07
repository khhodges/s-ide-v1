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
let steps=0;
while(steps<10000&&!sim.halted&&!sim.faultLog.length){
    recent.push({bootStep:sim.bootStep,pc:sim.pc,slot:sim.cr[14].word0&65535});
    if(recent.length>12)recent.shift();
    if(sim.bootStep<3)sim._bootStep();else sim.step();
    steps++;
}
const result={
    imageHash:record.imageHash,sourceFingerprint:record.sourceFingerprint,
    unchangedImage:true,steps,halted:sim.halted,firstFault:sim.faultLog[0]||null,
    recent,qualified:false,hardwareTested:false,fpgaImageReleased:false};
// A clean HALT is not qualification of named values and returned Text.
if(!result.firstFault)result.reason='No integrity/fault evidence or verified named-value/Text success; review the bounded stop.';
fs.writeFileSync(directory+'/qualification.json',JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({imageHash:result.imageHash,steps,qualified:false,
    firstFault:result.firstFault&&{type:result.firstFault.type,
        slot:result.firstFault.faultingAbstractionSlot,pc:result.firstFault.pc,
        word:result.firstFault.faultRawWord},hardwareTested:false,
    fpgaImageReleased:false},null,2));
process.exitCode=2;
