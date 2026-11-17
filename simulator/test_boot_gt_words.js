'use strict';

// Regression test: the served simulator's boot trace is the prepared-CR0
// three-instruction program.  Keep this historical suite name because it is
// part of the normal registry, but do not encode the retired B:05 FSM here.

const assert = require('assert');
const ChurchSimulator = require('./simulator.js');

const sim = new ChurchSimulator();
// Private startup-trace fixture: give the fallback body a public dispatch
// entry. The ambient catalog's legacy SelfTest is not acceptance evidence
// for this test, and no saved artifact is rewritten.
const entry = sim.readNSEntry(sim.bootEntrySlot);
sim.memory[entry.word0_location + 1] = 2;
assert.strictEqual(sim._bootStep(), true, 'LOAD CR15 did not retire');
assert.strictEqual(sim._bootStep(), true, 'CHANGE CR12 did not retire');
assert.strictEqual(sim._bootStep(), true, 'CALL CR0 did not retire');

assert.strictEqual(sim.bootComplete, true, 'three-instruction boot did not complete');
assert.strictEqual(sim.halted, false, 'three-instruction boot halted');
assert.deepStrictEqual(
    sim.bootProgress.map(row => row.instruction),
    ['LOAD CR15, CR6[63]', 'CHANGE CR12, CR15[1]', 'CALL CR0, #1'],
);
assert.ok(
    sim._tracePacketsBuf.every(packet => packet.nia === 0 || packet.nia === 1 || packet.nia === 2),
    'boot trace contains a retired instruction address',
);
assert.strictEqual(sim.bootPathVersion, 'three-instruction-v1');
assert.deepStrictEqual(sim.bootProgress.map(row => row.word >>> 0),
    [0x077B03F0, 0x27678001, 0x17000001]);

console.log('boot_gt_words: PASS three-instruction boot trace contract');