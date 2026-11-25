'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');

global.ChurchAssembler = require('./assembler');
const Compiler = require('./cloomc_compiler');
const {buildLump} = require('./lump_builder');

const source = fs.readFileSync(
    __dirname + '/examples/candidates/alice-reveal-call-loop.cloomc', 'utf8');
const assembler = new global.ChurchAssembler();
const compiler = new Compiler();
const result = compiler.compileAssembly(source, []);
assert.deepEqual(result.errors, []);
const built = buildLump(result);
assert(!built.errors?.length);

const method = result.methods.find(item => item.name === 'Run');
assert(method, 'missing Run method');
const instructions = method.code.map(word =>
    assembler.disassemble(word >>> 0));

assert.match(instructions[0], /^IADD\s+DR1, DR0, #731$/);
assert.match(instructions[1], /^LOAD\s+CR1, CR6\[0x0001\]$/);
assert.match(instructions[2], /^CALL\s+CR1, sel=0$/,
    'seed Alice once before the repeated read-only call');
assert.match(instructions[3], /^LOAD\s+CR1, CR6\[0x0001\]$/,
    'reload the target E-GT after each matched return');
assert.match(instructions[4], /^CALL\s+CR1, sel=1$/,
    'loop over Alice.Reveal');
assert.match(instructions[5], /^BRANCH\s+-2$/,
    'branch to the target reload and CALL');
assert.equal(method.code.length, 6, 'no return or terminating HALT in the loop');

console.log('PASS: Alice.Reveal CALL repeats after each matched return.');
