'use strict';
// Disposable RAM only. Shared authored instruction words for the RTL probe.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const Assembler = require('../../simulator/assembler');
const {fixture, checkContext} = require('./cr6_contract_fixture');

function assemble(source) {
    const result = new Assembler().assemble(source);
    assert.deepEqual(result.errors, []);
    return Array.from(result.words);
}
const caller = assemble([
    ...Array.from({length:10}, (_,i) => `IADD DR${i+1}, DR0, #${101+i}`),
    'MCMP DR0, DR0', 'LOAD CR1, CR6, #1', 'CALL CR1, #0', 'done:', 'BRANCH done',
].join('\n'));
const callee = assemble([
    ...Array.from({length:10}, (_,i) => `IADD DR${i+1}, DR0, #${201+i}`),
    'RETURNAL #4095',
].join('\n'));
// Independent encoding assertions; no per-engine translation.
assert.deepEqual(caller.slice(0,10),
    Array.from({length:10}, (_,i) => (0xaf004000 | ((i+1)<<19) | (101+i)) >>> 0));
assert.deepEqual(callee.slice(0,10),
    Array.from({length:10}, (_,i) => (0xaf004000 | ((i+1)<<19) | (201+i)) >>> 0));
assert.equal(callee.at(-1), 0x1f000fff);
const bytes = Buffer.alloc((caller.length + callee.length) * 4);
[...caller,...callee].forEach((word,i) => bytes.writeUInt32LE(word,i*4));
const program = {caller, callee,
    sha256:crypto.createHash('sha256').update(bytes).digest('hex'),
    callIndex:12, returnIndex:10, continuationIndex:13};

function run() {
    const {sim, install, activate} = fixture(true);
    const service = install(31, [2,...callee]);
    const entry = install(30, [2,...caller], [service.gt]);
    for (const [domain,words] of [[entry,caller],[service,callee]])
        assert.deepEqual(Array.from(sim.memory.slice(domain.base+2,domain.base+2+words.length)),words);
    activate(entry); sim.pc = 1;
    const result = {program, engine:'JavaScript simulator', snapshots:{}};
    const snapshot = () => ({
        dr:Array.from(sim.dr.slice(1,11)),
        cr5:[sim.cr[5].word0,sim.cr[5].word1,sim.cr[5].word2],
        cr6:[sim.cr[6].word0,sim.cr[6].word1,sim.cr[6].word2],
        cr14:[sim.cr[14].word0,sim.cr[14].word1,sim.cr[14].word2],
        flags:['N','Z','C','V'].map(k=>Number(sim.flags[k])),
        sto:sim.sto, stackDepth:sim.callStack.length,
    });
    let calls = 0, returns = 0;
    const executed = [];
    for (let steps = 0; steps < 256; steps++) {
        assert(!sim.halted, 'unexpected halt');
        const base = sim.cr[14].word1;
        if (base === entry.base && sim.pc === 1 + program.callIndex)
            result.snapshots.before_call = snapshot();
        if (base === service.base && sim.pc === 1 + program.returnIndex)
            result.snapshots.before_return = snapshot();
        if (base === entry.base && sim.pc === 1 + program.continuationIndex) {
            result.snapshots.after_return = snapshot();
            checkContext(sim, entry);
            assert.equal(calls,1); assert.equal(returns,1);
            assert.equal(sim.callStack.length,result.snapshots.before_call.stackDepth);
            assert.equal(sim.sto,result.snapshots.before_call.sto);
            assert.deepEqual(result.snapshots.before_call.dr,
                Array.from({length:10},(_,i)=>101+i));
            assert.deepEqual(result.snapshots.before_return.dr,
                Array.from({length:10},(_,i)=>201+i));
            assert.deepEqual(result.snapshots.after_return.dr,
                [201,202,203,104,105,106,107,108,109,110]);
            assert.deepEqual(result.snapshots.after_return.cr5,result.snapshots.before_call.cr5);
            assert.deepEqual(result.snapshots.after_return.cr6,result.snapshots.before_call.cr6);
            assert.deepEqual(result.snapshots.after_return.cr14.slice(1),
                result.snapshots.before_call.cr14.slice(1));
            // The helper initially activates an RX view. Ordinary simulator
            // RETURN reconstructs X from the protected caller E identity.
            assert.equal(result.snapshots.after_return.cr14[0],
                sim.createGT(sim.parseGT(entry.gt).gt_seq,entry.slot,{X:1},1) >>> 0);
            assert.deepEqual(result.snapshots.after_return.flags,result.snapshots.before_call.flags);
            assert.deepEqual(executed,[...caller.slice(0,program.continuationIndex),...callee]);
            return {...result, calls, returns, steps, fault:null, executed};
        }
        executed.push(sim.memory[base+1+sim.pc] >>> 0);
        const step = sim.step();
        if (step?.instr?.opcode === 2) calls++;
        if (step?.instr?.opcode === 3) returns++;
    }
    throw new Error('CALL/RETURN probe exceeded its finite observer limit');
}

if (require.main === module)
    console.log(JSON.stringify(process.argv.includes('--program') ? program : run()));
module.exports = {program, run};
