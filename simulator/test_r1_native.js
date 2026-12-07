'use strict';
// Private simulator RAM only. Native instruction execution, not physical FPGA
// evidence. Oracle helpers below construct expectations, never runtime results.
const assert = require('node:assert/strict');
const {fixture, Sim} = require('../tests/simulator/cr6_contract_fixture');
const Assembler = require('./assembler');
const {R1_TYPES: T, emitR1Validation, emitR1Encoding} = require('./r1_native');

// Independent serial CRC recurrence (not imported from either emitter/codec).
function seal(type, payload) {
    assert(Number.isInteger(type) && type >= 0 && type <= 7);
    assert(payload >= 0n && payload < (1n << 56n));
    const bits = type.toString(2).padStart(3, '0') +
        payload.toString(2).padStart(56, '0') + '00000';
    let remainder = 0;
    for (const bit of bits) {
        remainder = (remainder << 1) | Number(bit);
        if (remainder & 32) remainder ^= 0x25;
    }
    return [((type * 0x20000000) | (remainder << 24) |
        Number(payload >> 32n)) >>> 0, Number(payload & 0xffffffffn)];
}
function flip(words, bit) {
    const out = words.slice();
    out[bit < 32 ? 1 : 0] = (out[bit < 32 ? 1 : 0] ^ (1 << (bit % 32))) >>> 0;
    return out;
}
const hex = words => words.map(w => '0x' + w.toString(16).padStart(8, '0'));
const kernels = new Map();
let trials = 0, passes = 0, rejects = 0, maxSteps = 0;

function kernel(type, encode = false) {
    const key = `${type}:${encode}`;
    if (kernels.has(key)) return kernels.get(key);
    const emitted = (encode ? emitR1Encoding : emitR1Validation)(
        {expectedType: type, prefix: `r1_${type}_${encode ? 'seal' : 'check'}`});
    const asm = new Assembler();
    const body = asm.assemble(emitted.source +
        '\nIADD DR1, DR0, #0\nRETURNAL #4095');
    assert.deepEqual(body.errors, []);
    // Kernel touches no auxiliary CRs. Keep all current caller descriptors in
    // this fixture; this mask is not imposed as a universal production ABI.
    const {sim, install, compile, activate} = fixture(true);
    const callee = install(31, [2, ...body.words]); // Canonical one-method prefix.
    const caller = compile(30,
        'LOAD CR1, CR6, #1\nCALL CR1, #0\nIADD DR10, DR0, #77\nHALT',
        [callee.gt]);
    activate(caller);
    sim.pc = 1;
    sim.fault = Sim.prototype.fault; // Real native fault path, never a mock.
    const baseline = {
        memory: sim.memory.slice(), cr: structuredClone(sim.cr),
        stack: structuredClone(sim.callStack), sto: sim.sto,
    };
    const counts = {words: body.words.length, maxSteps: 0};
    function run(words, reason = null, resultWords = words, flags = 0) {
        trials++;
        sim.memory.set(baseline.memory);
        sim.cr = structuredClone(baseline.cr);
        sim.callStack = structuredClone(baseline.stack);
        sim.sto = baseline.sto;
        sim.dr.fill(0);
        sim.dr[1] = 0xdead;
        sim.dr[2] = words[0]; sim.dr[3] = words[1];
        for (let i = 11; i <= 15; i++) sim.dr[i] = 0x12340000 + i;
        sim.flags = {N: !!(flags & 1), Z: !!(flags & 2), C: !!(flags & 4), V: !!(flags & 8)};
        const preserved = Array.from(sim.dr.slice(11));
        const heap = {...sim.cr[5]};
        const heapBefore = sim.memory.slice(heap.word1, heap.word1 + heap.word2 + 1);
        sim.pc = 1; sim.halted = false; sim.running = false;
        sim.faultLog = []; sim.stepCount = 0; sim.output = '';
        let steps = 0, calls = 0, returns = 0;
        while (!sim.halted && steps < emitted.maxInstructions + 16) {
            const step = sim.step();
            steps++;
            if (step?.instr?.opcode === 2) calls++;
            if (step?.instr?.opcode === 3) returns++;
        }
        counts.maxSteps = Math.max(counts.maxSteps, steps);
        maxSteps = Math.max(maxSteps, steps);
        assert(sim.halted, `${key} exceeded native watchdog`);
        assert.equal(calls, 1, 'execute actual CALL and dispatch, not a host entry callback');
        assert.deepEqual(Array.from(sim.dr.slice(11)), preserved,
            'native instructions do not clobber DR11..15');
        assert.deepEqual(sim.memory.slice(heap.word1, heap.word1 + heap.word2 + 1),
            heapBefore, 'register-only kernel writes no caller heap data');
        assert.equal(sim.cr[5].word0, heap.word0, 'CR5 authority unchanged');
        if (reason) {
            rejects++;
            assert.equal(returns, 0, 'rejected input cannot retire RETURN');
            assert.equal(sim.dr[1], 0xdead, 'no success status is published');
            assert.notEqual(sim.dr[10], 77, 'caller continuation did not run');
            assert.deepEqual(Array.from(sim.dr.slice(2, 4)), words,
                'original rejected input words remain unchanged');
            assert.equal(sim.faultLog.length, 1);
            const event = sim.faultLog[0];
            assert.equal(event.type, 'INVALID_OP');
            assert.equal(event.faultRawWord, 0xf7000000);
            const trap = emitted.traps.find(t => t.reason === reason);
            assert.equal(event.physicalPC, callee.base + 2 + asm.labels[trap.label],
                `executed ${reason} rejection branch on original input ${hex(words)}`);
            const count = sim.stepCount;
            assert.equal(sim.step(), null);
            assert.equal(sim.stepCount, count, 'halted fault cannot fall through');
        } else {
            passes++;
            assert.equal(sim.faultLog.length, 0, JSON.stringify(sim.faultLog));
            assert.equal(returns, 1, 'successful check executes actual RETURN');
            assert.equal(sim.dr[1], 0);
            assert.equal(sim.dr[10], 77, 'caller continuation ran');
            assert.deepEqual(Array.from(sim.dr.slice(2, 4)), resultWords);
            assert.equal(sim.sto, baseline.sto, 'protected CALL frame was popped');
            assert.equal(sim.callStack.length, baseline.stack.length);
            assert.equal(sim.cr[14].word1, caller.base, 'normal caller context restored');
        }
    }
    const value = {run, counts, emitted};
    kernels.set(key, value);
    return value;
}

const valid = [
    [T.Decimal10, 0n],
    [T.Decimal10, 0x0000001000000000n], // +1
    [T.Decimal10, (1n << 52n) | 0x1000000000n], // -1
    [T.Decimal10, (0x99n << 40n) | 0x9999999999n], // largest positive finite
    [T.Decimal10, (1n << 52n) | (1n << 48n) |
        (0x99n << 40n) | 0x1000000000n], // smallest negative magnitude
    [T.Decimal10, 0x0000023865000000n], // example total
    [T.Binary56, 0n],
    [T.Binary56, 0xffffffffffffffn],
    [T.Key, 0x41n], [T.Key, 0x5an],
    [T.String, 0n], [T.String, 0x48454c4c4f0000n],
    [T.String, 0x207e4142434445n],
    [T.Escape, 0n], [T.Escape, 0xffffffffffffffn],
];
// Explicit known vectors guard the independent constructor itself.
assert.deepEqual(seal(T.Decimal10, 0n), [0x32000000, 0]);
assert.deepEqual(seal(T.Decimal10, 0x0000023865000000n), [0x31000238, 0x65000000]);
assert.deepEqual(seal(T.String, 0x48454c4c4f0000n), [0x9a48454c, 0x4c4f0000]);

for (const [index, [type, payload]] of valid.entries()) {
    const words = seal(type, payload);
    kernel(type).run(words);
    const candidate = [(words[0] & 0xe0ffffff) >>> 0, words[1]];
    kernel(type, true).run(candidate, null, words);
    // Six representative fixtures cover every bit, including every type.
    if ([0, 3, 6, 8, 11, 14].includes(index))
        for (let bit = 0; bit < 64; bit++) kernel(type).run(flip(words, bit), 'CHECK');
}
console.log('PASS valid values, canonical encoding and six fixtures x 64 native single-bit rejection paths.');

// Decimal sign/exponent boundaries and all ten positions of bad BCD digits.
for (const sign of [0n, 1n])
    for (const exponentSign of [0n, 1n])
        for (const exponent of [0x01n, 0x99n])
            for (const mantissa of [0x1000000000n, 0x9999999999n]) {
                const payload = (sign << 52n) | (exponentSign << 48n) |
                    (exponent << 40n) | mantissa;
                const words = seal(T.Decimal10, payload);
                kernel(T.Decimal10).run(words);
                kernel(T.Decimal10, true).run(
                    [(words[0] & 0xe0ffffff) >>> 0, words[1]], null, words);
            }
const malformed = [
    [T.Decimal10, 1n],                          // Unnormalized nonzero.
    [T.Decimal10, 1n << 52n],                   // Negative zero.
    [T.Decimal10, 1n << 40n],                   // Zero with nonzero exponent.
    [T.Decimal10, (1n << 48n) | 0x1000000000n],  // Negative exponent zero.
    [T.Decimal10, (2n << 52n) | 0x1000000000n],  // Mantissa sign nibble.
    [T.Decimal10, (2n << 48n) | 0x1000000000n],  // Exponent sign nibble.
    [T.Decimal10, (0xan << 40n) | 0x1000000000n],
    [T.Decimal10, (0xan << 44n) | 0x1000000000n],
    [T.Key, 0x40n], [T.Key, 0x5bn], [T.Key, 0x141n], [T.Key, 0x10000000041n],
    [T.String, 0x41004200000000n],              // Nonzero after padding.
    [T.String, 0x1f000000000000n],
    [T.String, 0x7f000000000000n],
];
for (let position = 0n; position < 10n; position++)
    malformed.push([T.Decimal10, 0x1000000000n | (0xan << (position * 4n))]);
for (const [type, payload] of malformed) {
    const words = seal(type, payload); // Fresh VALID CRC, bad canonical data.
    kernel(type).run(words, 'ENCODING');
    kernel(type, true).run([(words[0] & 0xe0ffffff) >>> 0, words[1]], 'ENCODING');
}

for (const type of [0, 2, 3, 4, 5, 6, 7]) {
    const words = seal(type, 0n);
    kernel(T.Decimal10).run(words, 'TYPE');
    kernel(T.Decimal10, true).run([(words[0] & 0xe0ffffff) >>> 0, words[1]], 'TYPE');
    kernel(T.Decimal10).run(flip(words, 0), 'CHECK', words);
}
// Encoder is NOT a repair path for a value that already carries check bits.
kernel(T.Decimal10, true).run([0x32000000, 0], 'ENCODING');
for (let flags = 0; flags < 16; flags++) {
    kernel(T.Decimal10).run([0x31000238, 0x65000000], null, undefined, flags);
    kernel(T.Decimal10).run([0x31000238, 0x65000001], 'CHECK', undefined, flags);
}

// Exhaust all double flips OFFLINE; execute all 35 escaped-check cases plus
// 64 distributed rejected-check cases NATIVELY. Do not claim 2016 native runs.
let doubleRejected = 0, doubleEscaped = 0, nativeDoubleRejected = 0;
const binaryZero = seal(T.Binary56, 0n);
for (let i = 0; i < 64; i++)
    for (let j = i + 1; j < 64; j++) {
        const words = flip(flip(binaryZero, i), j);
        const type = words[0] >>> 29;
        const payload = (BigInt(words[0] & 0xffffff) << 32n) | BigInt(words[1]);
        const checkMatches = (seal(type, payload)[0] >>> 24 & 31) === (words[0] >>> 24 & 31);
        if (!checkMatches) {
            doubleRejected++;
            if (doubleRejected % 31 === 0 || doubleRejected === 1981) {
                kernel(T.Binary56).run(words, 'CHECK');
                nativeDoubleRejected++;
            }
        } else {
            // A matching CRC may still be rejected by the expected-type gate.
            kernel(T.Binary56).run(words, type === T.Binary56 ? null : 'TYPE');
            doubleEscaped++;
        }
    }
assert.equal(doubleRejected, 1981);
assert.equal(doubleEscaped, 35);
assert.equal(nativeDoubleRejected, 64);

// A concrete pair of payload flips passes CRC AND Binary56 canonical/type
// gates. Report changed returned data rather than pretending all faults detect.
let concreteEscape;
for (let i = 0; i < 56 && !concreteEscape; i++)
    for (let j = i + 1; j < 56; j++) {
        const words = flip(flip(binaryZero, i), j);
        const payload = (BigInt(words[0] & 0xffffff) << 32n) | BigInt(words[1]);
        if (seal(T.Binary56, payload)[0] === words[0]) {
            concreteEscape = {bits: [i, j], words: hex(words)};
            kernel(T.Binary56).run(words);
            break;
        }
    }
assert(concreteEscape);
// Fail-closed emitter configuration and independent labels for composition.
for (const expectedType of [undefined, 0, 6, 7, 1.5, '1'])
    assert.throws(() => emitR1Validation({expectedType}), RangeError);
assert.throws(() => emitR1Validation({expectedType: 1, prefix: 'bad label'}), TypeError);
const combined = new Assembler().assemble(
    emitR1Validation({expectedType: 1, prefix: 'first'}).source + '\n' +
    emitR1Validation({expectedType: 1, prefix: 'second'}).source + '\nHALT');
assert.deepEqual(combined.errors, []);

console.log(`PASS native R1: ${trials} trials, ${passes} normal returns, ${rejects} native Hard Faults; max ${maxSteps} instructions including fixture.`);
console.log('Offline double flips: 1981 rejected checks, 35 escaped checks. Native: 64 rejected-check cases and all 35 escaped-check cases; type gates tested separately.');
console.log('Undetected changed Binary56 payload:', JSON.stringify(concreteEscape));
console.log('Kernel resources:', JSON.stringify([...kernels].map(([name, k]) =>
    ({name, ...k.counts, heapWords: k.emitted.heapWords}))));
console.log('Private RAM, ordinary fetch/decode, real CALL/RETURN and native fault path; NOT physical FPGA qualification.');
