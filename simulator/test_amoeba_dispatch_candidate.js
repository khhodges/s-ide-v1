'use strict';
// Offline compiler/interface evidence only, not dual-Namespace execution.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const Compiler = require('./cloomc_compiler');
const Builder = require('./lump_builder');

const source = fs.readFileSync(path.join(__dirname,
    'cloomc/amoeba_dispatch_candidate.cloomc'), 'utf8');
const result = new Compiler().compile(source, [], {tupleLayout:{
    thread:'Boot.Thread', instance:'thread.self', heapWords:32,
    reservations:[{name:'Turn', type:'U32', offset:0, words:1, initial:1}]
}});
assert.deepEqual(result.errors, []);
const packed = Builder.buildLump(result);
const api = Builder.buildApiDefinition(result, packed.words);
assert.equal(packed.cc, 3);
assert.deepEqual(result.capabilities.map(c => c.name),
    ['SELF', 'ide.threads', 'ide.nextNamespace']);
assert.equal(api.methods.length, 1);
assert.equal(api.methods[0].name, 'Start');
const code = packed.words.slice(1, packed.cw + 1).map(w => w >>> 0);
assert.deepEqual(result.methods[0].code.map(w => w >>> 0), [
    0xaf104001, // Root setup: DR2 = 1.
    0x8f128000, // Root setup: write Turn through the bound CR5 heap.
    0x17040021, // CALL through CR6 row 1, declared method selector 0.
    0xb778c000, // MCMP DR1, #0.
    0xb8800003, // Nonzero status branches to HARDFAULT, never to SWITCH.
    0x2f030020, // SWITCH through CR6 row 2.
    0xbf040004, // Resume after SWITCH, then branch back to CALL.
    0xf7000000, // Existing HARDFAULT encoding.
], 'exact loop and error-path instruction bytes');
assert(code.includes(0x2f030020), 'SWITCH uses maintained CR6 row-2 encoding');
assert.equal(code.filter(w => (w >>> 27) === 5).length, 1,
    'one native Namespace SWITCH');
assert(!code.some(w => (w >>> 27) === 4),
    'Amoeba no longer executes worker CHANGE');
const dependencies = api.symbolic_binding.dependencies;
assert.deepEqual(dependencies.map(d => [d.name, d.rights, d.relocation_row]), [
    ['SELF', ['E'], 0],
    ['ide.threads', ['E'], 1],
    ['ide.nextNamespace', [], 2],
]);
console.log('PASS Amoeba dispatcher compiles with three capabilities, one Start method,');
console.log('     native root tuple setup and Namespace SWITCH; no worker identities.');
console.log('NOTE threads.runNext implementation/binding and reciprocal image execution');
console.log('     remain separate requirements; no saved LUMPs or image were modified.');
