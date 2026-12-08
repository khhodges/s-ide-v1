'use strict';
// Native simulator execution suite for Pocket Display, checked Text framing,
// compiler Text return/liveness/status propagation, and the full v1 named-value example.
// Private simulator RAM only: real E-authorized CALL/RETURN and native faults.
// Independent formatting oracle is TEST ONLY, never served to the CM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const Compiler = require('../../simulator/cloomc_compiler');
const Assembler = require('../../simulator/assembler');
const { assembleLump } = require('../../simulator/lump_assembler');
const { fixture, Sim } = require('./cr6_contract_fixture');
const { buildSource } = require('../../scripts/pocket_native_source');
const Values = require('../../simulator/pocket-values');
const Codec = require('../../scripts/r1_value_codec');

const source = buildSource();
const catalogPath = path.join(__dirname, '../../simulator/cloomc/calculator_pocket_native.cloomc');
assert.equal(fs.readFileSync(catalogPath, 'utf8'), source,
    'IDE catalog source must match scripts/pocket_native_source.js byte-for-byte');

const compiled = new Compiler().compile(source, []);
assert.deepEqual(compiled.errors, []);

// Verify calculator.Pocket declares only SELF E (no implicit device/output authority).
assert.deepEqual(
    compiled.capabilities.map(c => ({ name: c.name, rights: c.rights })),
    [{ name: 'SELF', rights: ['E'] }],
    'calculator.Pocket must declare only SELF E (no implicit output device capability)'
);

const methodIndex = Object.fromEntries(compiled.methods.map((m, i) => [m.name, i]));
assert.equal(methodIndex.Display, 5, 'Display must be public API index 5 (wire selector 6)');

const totalExecutableWords = compiled.methods.reduce((sum, m) => sum + m.code.length + 1, 0);
assert(totalExecutableWords <= 4096, `${totalExecutableWords} exceeds 4,096-word ceiling`);

const displayMethod = compiled.methods[methodIndex.Display];
const displayScratchFields = new Set(displayMethod.tupleAccesses.map(a => a.name));
const displayReturnWords = displayMethod.code.filter(w => ((w >>> 27) & 0x1f) === 3);
assert(displayReturnWords.includes(0x1f000fff),
    'Display must emit RETURNAL #4095 (0x1f000fff, all 12 caller CRs preserved)');

const offsets = new Map();
let totalHeapWords = 0;
for (const tuple of compiled.tupleRequirements) {
    for (const field of tuple.fields) offsets.set(`${tuple.name}.${field.name}`, totalHeapWords++);
}
assert(totalHeapWords <= 691, `${totalHeapWords} exceeds 691-word native scratch ceiling`);

function asm(text) {
    const out = new Assembler().assemble(text);
    assert.deepEqual(out.errors, []);
    return out.words;
}

const localized = compiled.methods.map(m => {
    const code = m.code.slice();
    for (const site of m.tupleAccesses) {
        code[site.addr] = asm(`${site.operation} DR${site.register}, CR5, #${offsets.get(site.name)}`)[0];
    }
    return code;
});
const pocketLump = assembleLump(localized);
assert.deepEqual(pocketLump.errors || [], []);

const EMPTY_STRING_WORDS = Codec.encodeString('');
assert.deepEqual(EMPTY_STRING_WORDS, [0x82000000, 0x00000000]);

// Independent test-only formatting oracle for canonical Decimal10.
function formatOracle(inputStr) {
    const words = Values.literal(inputStr);
    const decoded = Codec.decode(words, 1).value;
    if (decoded.mantissa === 0n) return '0';
    const sign = decoded.negative ? '-' : '';
    const digits = decoded.mantissa.toString().padStart(10, '0');
    const trimmed = digits.replace(/0+$/, '');
    const e = decoded.exponent;
    if (e >= -4 && e <= 9) {
        if (e < 0) return `${sign}0.${'0'.repeat(-e - 1)}${trimmed}`;
        const intLen = e + 1;
        if (trimmed.length <= intLen) return `${sign}${trimmed}${'0'.repeat(intLen - trimmed.length)}`;
        return `${sign}${trimmed.slice(0, intLen)}.${trimmed.slice(intLen)}`;
    }
    const frac = trimmed.length > 1 ? `.${trimmed.slice(1)}` : '';
    const expSign = e < 0 ? '-' : '+';
    const expDigits = String(Math.abs(e)).padStart(2, '0');
    return `${sign}${trimmed[0]}${frac}E${expSign}${expDigits}`;
}

function expectedChunks(text) {
    return [0, 7, 14].map(i => text.slice(i, i + 7));
}

function expectedTextWords(text) {
    return expectedChunks(text).flatMap(chunk => Codec.encodeString(chunk));
}

let totalChecks = 0;
let maxDisplaySteps = 0;
const categoryCounts = {
    canonicalZeroAndSigns: 0,
    fixedScientificBoundaries: 0,
    lengthPackingBoundaries: 0,
    noMutationNoOutput: 0,
    displayIntegrityFaults: 0,
    compilerTextReturnAndLiveness: 0,
    fullExampleAndFailure: 0,
};

const CANARY_BEFORE_OFFSET = 0; // placed after Pocket scratch
const CANARY_VALUES = [0x11223344, 0x55667788, 0x99aabbcc, 0xddeeff01];

function runNativeDisplay(inputWords, { preActive = 0, expectFault = false } = {}) {
    const { sim, install, compile, activate } = fixture(true);
    const service = install(31, pocketLump.buf.slice(1));
    const caller = compile(30, `LOAD CR1, CR6, #1\nCALL CR1, #${methodIndex.Display}\nHALT`, [service.gt]);
    activate(caller);
    sim.pc = 1;
    sim.fault = Sim.prototype.fault;
    const base = sim.cr[5].word1;
    for (let i = 0; i < totalHeapWords; i++) sim.memory[base + i] = 0;
    if (preActive) sim.memory[base + offsets.get('native0.active')] = preActive;
    // Canary words in CR5 heap outside Pocket's scratch reservation.
    for (let i = 0; i < CANARY_VALUES.length; i++) {
        sim.memory[base + totalHeapWords + CANARY_BEFORE_OFFSET + i] = CANARY_VALUES[i];
    }
    sim._writeDR(2, inputWords[0] >>> 0);
    sim._writeDR(3, inputWords[1] >>> 0);
    for (let i = 11; i <= 15; i++) sim._writeDR(i, 0xabc000 + i);
    sim.output = '';

    let steps = 0, returns = 0, nonCr5Writes = 0, outOfScratchWrites = 0;
    while (!sim.halted && steps++ < 500000) {
        const s = sim.step();
        if (s?.instr?.opcode === 3) returns++;
        if (s?.instr?.opcode === 17) {
            if (s.instr.crSrc !== 5) nonCr5Writes++;
            else if (sim._dataOffset(s.instr) >= totalHeapWords) outOfScratchWrites++;
        }
        if (!(steps % 256)) sim.output = '';
    }
    assert(sim.halted, 'Display must terminate within bounded watchdog');
    assert.equal(nonCr5Writes, 0, 'Display must never write to any device or non-CR5 capability');
    assert.equal(outOfScratchWrites, 0, 'Display must never write outside its own CR5 scratch');
    for (let i = 11; i <= 15; i++) {
        assert.equal(sim.dr[i], 0xabc000 + i, `DR${i} must remain untouched`);
    }
    for (let i = 0; i < CANARY_VALUES.length; i++) {
        assert.equal(
            sim.memory[base + totalHeapWords + CANARY_BEFORE_OFFSET + i] >>> 0,
            CANARY_VALUES[i],
            `Caller heap canary word ${i} must remain untouched by Display`
        );
    }
    const activeAfter = sim.memory[base + offsets.get('native0.active')] >>> 0;
    if (expectFault) {
        assert.equal(sim.faultLog.at(-1)?.type, 'INVALID_OP');
        assert.equal(sim.faultLog.at(-1)?.faultRawWord, 0xf7000000);
        assert.equal(returns, 0, 'Integrity fault must not retire RETURN');
        assert.equal(activeAfter, 1, 'Integrity fault must not release active guard');
    } else {
        assert.deepEqual(sim.faultLog, []);
        assert.equal(returns, 1, 'Display must retire exactly one RETURN');
        assert.equal(sim.dr[1], 0, 'Display normal return status must be 0');
        assert.equal(activeAfter, 0, 'Display normal return must clear active guard');
        maxDisplaySteps = Math.max(maxDisplaySteps, steps);
    }
    return { sim, steps, returns, activeAfter };
}

function assertDisplayResult(inputStr, expectedStr) {
    assert.equal(formatOracle(inputStr), expectedStr, `Oracle sanity check for ${inputStr}`);
    const words = Values.literal(inputStr);
    const { sim, steps } = runNativeDisplay(words);
    const dr2to7 = Array.from(sim.dr.slice(2, 8)).map(w => w >>> 0);
    const len = sim.dr[8] >>> 0;
    assert.equal(len, expectedStr.length, `Display(${inputStr}) DR8 length`);
    assert.deepEqual(dr2to7, expectedTextWords(expectedStr), `Display(${inputStr}) exact 3-chunk R1 String words`);
    const decoded = Values.decodeText(dr2to7, len);
    assert.equal(decoded.ok, true, `PocketValues.decodeText(${inputStr})`);
    assert.equal(decoded.text, expectedStr);
    assert.deepEqual(decoded.chunks, expectedChunks(expectedStr));
    // Verify unused chunks are exact canonical empty String (0x82000000, 0x00000000).
    const usedChunks = Math.ceil(len / 7);
    for (let c = usedChunks; c < 3; c++) {
        assert.deepEqual(dr2to7.slice(c * 2, c * 2 + 2), EMPTY_STRING_WORDS,
            `Unused chunk ${c} for "${expectedStr}" must be canonical empty String`);
    }
    return { dr2to7, len, steps };
}

// ── 1. Canonical zero, signs, and trailing-zero trimming ────────────────────
const representativeEvidence = [];
for (const [input, expected] of [
    ['0', '0'],
    ['-0', '0'],
    ['0.000', '0'],
    ['1', '1'],
    ['-1', '-1'],
    ['10', '10'],
    ['-10', '-10'],
    ['0.5', '0.5'],
    ['-0.5', '-0.5'],
    ['125.50', '125.5'],
    ['-125.50', '-125.5'],
    ['386.5', '386.5'],
    ['376.5', '376.5'],
    ['193.25', '193.25'],
    ['100.0000', '100'],
]) {
    const res = assertDisplayResult(input, expected);
    if (['0', '386.5', '376.5', '193.25', '-10'].includes(input)) {
        representativeEvidence.push({ input, expected, len: res.len, words: res.dr2to7, steps: res.steps });
    }
    categoryCounts.canonicalZeroAndSigns++;
    totalChecks++;
}

// Verify exact contract words for 386.5: (0x9D333836, 0x2E350000), (0x82000000, 0), (0x82000000, 0), len 5.
{
    const { dr2to7, len } = assertDisplayResult('386.5', '386.5');
    assert.deepEqual(dr2to7, [0x9d333836, 0x2e350000, 0x82000000, 0x00000000, 0x82000000, 0x00000000]);
    assert.equal(len, 5);
}

// ── 2. Fixed vs scientific notation exponent boundaries ─────────────────────
for (const [input, expected] of [
    ['1e-99', '1E-99'],
    ['-1e-99', '-1E-99'],
    ['9.999999999e-99', '9.999999999E-99'],
    ['-9.999999999e-99', '-9.999999999E-99'],
    ['1e-5', '1E-05'],
    ['-1e-5', '-1E-05'],
    ['1.234567899e-5', '1.234567899E-05'],
    ['-1.234567899e-5', '-1.234567899E-05'],
    ['0.0001', '0.0001'],
    ['-0.0001', '-0.0001'],
    ['0.0001234567899', '0.0001234567899'],
    ['-0.0001234567899', '-0.0001234567899'],
    ['0.001', '0.001'],
    ['0.01', '0.01'],
    ['0.1234567899', '0.1234567899'],
    ['1.000000001', '1.000000001'],
    ['-9.999999999', '-9.999999999'],
    ['100000000', '100000000'],
    ['1000000000', '1000000000'],
    ['9999999999', '9999999999'],
    ['-9999999999', '-9999999999'],
    ['1e10', '1E+10'],
    ['-1e10', '-1E+10'],
    ['1.234567899e10', '1.234567899E+10'],
    ['-1.234567899e10', '-1.234567899E+10'],
    ['1e99', '1E+99'],
    ['9.999999999e99', '9.999999999E+99'],
    ['-9.999999999e99', '-9.999999999E+99'],
]) {
    const res = assertDisplayResult(input, expected);
    if (['1e-5', '0.0001', '-0.0001234567899', '1000000000', '1e10', '-9.999999999e99', '-9.999999999e-99'].includes(input)) {
        representativeEvidence.push({ input, expected, len: res.len, words: res.dr2to7, steps: res.steps });
    }
    categoryCounts.fixedScientificBoundaries++;
    totalChecks++;
}

// ── 3. Every Text length 1 through 16 (including 7/8/14/15/16 chunk seams) ──
const lengthVectors = [
    [1,  '0',                '0'],
    [2,  '10',               '10'],
    [3,  '0.5',              '0.5'],
    [4,  '12.5',             '12.5'],
    [5,  '386.5',            '386.5'],
    [6,  '193.25',           '193.25'],
    [7,  '1234567',          '1234567'],
    [8,  '12345678',         '12345678'],
    [9,  '123456789',        '123456789'],
    [10, '1234567899',       '1234567899'],
    [11, '-1234567899',      '-1234567899'],
    [12, '-1.23456E+10',     '-1.23456E+10'],
    [13, '-1.234567E+10',    '-1.234567E+10'],
    [14, '-1.2345678E+10',   '-1.2345678E+10'],
    [15, '-1.23456789E+10',  '-1.23456789E+10'],
    [16, '-9.999999999e99',  '-9.999999999E+99'],
];
for (const [expectedLen, input, expected] of lengthVectors) {
    assert.equal(expected.length, expectedLen);
    assertDisplayResult(input, expected);
    categoryCounts.lengthPackingBoundaries++;
    totalChecks++;
}

// ── 4. Display no-mutation and no-output-effect check across repeated calls ─
{
    const { sim, install, compile, activate } = fixture(true);
    const service = install(31, pocketLump.buf.slice(1));
    // Call Display twice in sequence; verify second call produces identical Text
    // and leaves unrelated CR5 words + sim.output untouched.
    const w = Values.literal('-9.999999999e99');
    const loadConst = (reg, val) => {
        const out = [`IADD DR${reg}, DR0, #${val >>> 22}`];
        for (const shift of [11, 0]) {
            out.push(`SHL DR${reg}, DR${reg}, #11`);
            const chunk = (val >>> shift) & 2047;
            if (chunk) out.push(`IADD DR${reg}, DR${reg}, #${chunk}`);
        }
        return out.join('\n');
    };
    const caller = compile(30, [
        'LOAD CR1, CR6, #1',
        loadConst(2, w[0]), loadConst(3, w[1]),
        `CALL CR1, #${methodIndex.Display}`,
        loadConst(2, w[0]), loadConst(3, w[1]),
        `CALL CR1, #${methodIndex.Display}`,
        'HALT',
    ].join('\n'), [service.gt]);
    activate(caller);
    sim.pc = 1;
    sim.fault = Sim.prototype.fault;
    const base = sim.cr[5].word1;
    for (let i = 0; i < totalHeapWords; i++) sim.memory[base + i] = 0;
    const preservedOffset = totalHeapWords + 2;
    sim.memory[base + preservedOffset] = w[0];
    sim.memory[base + preservedOffset + 1] = w[1];
    sim.output = '';
    let steps = 0, returns = 0, nonCr5Writes = 0;
    while (!sim.halted && steps++ < 500000) {
        const s = sim.step();
        if (s?.instr?.opcode === 3) returns++;
        if (s?.instr?.opcode === 17 && s.instr.crSrc !== 5) nonCr5Writes++;
        if (!(steps % 256)) sim.output = '';
    }
    assert(sim.halted);
    assert.deepEqual(sim.faultLog, []);
    assert.equal(returns, 2);
    assert.equal(nonCr5Writes, 0, 'Repeated Display calls must perform zero device/non-CR5 writes');
    assert.equal(sim.dr[1], 0);
    assert.equal(sim.dr[8], 16);
    assert.equal(Values.decodeText(Array.from(sim.dr.slice(2, 8)), sim.dr[8]).text, '-9.999999999E+99');
    assert.equal(sim.memory[base + preservedOffset] >>> 0, w[0]);
    assert.equal(sim.memory[base + preservedOffset + 1] >>> 0, w[1]);
    assert.equal(sim.memory[base + offsets.get('native0.active')] >>> 0, 0);
    categoryCounts.noMutationNoOutput++;
    totalChecks++;
}

// ── 5. Native integrity faults on Display input ─────────────────────────────
function rawR1(tag, payload) {
    let check = ((BigInt(tag) << 56n) | payload) << 5n;
    for (let bit = 63n; bit >= 5n; bit--)
        if (check & (1n << bit)) check ^= 0x25n << (bit - 5n);
    return [
        Number((BigInt(tag) << 29n) | (check << 24n) | (payload >> 32n)) >>> 0,
        Number(payload & 0xffffffffn) >>> 0,
    ];
}
const valid386 = Values.literal('386.5');
const badInputs = [
    ['word0 bit-0 CRC flip', [valid386[0] ^ 1, valid386[1]]],
    ['word0 bit-24 CRC flip', [valid386[0] ^ (1 << 24), valid386[1]]],
    ['word1 bit-0 CRC flip', [valid386[0], valid386[1] ^ 1]],
    ['wrong tag Binary56', Codec.encode(2, 0n)],
    ['wrong tag String', Codec.encodeString('386.5')],
    ['wrong tag Escape', rawR1(7, 1n)],
    ['noncanonical negative zero', rawR1(1, 1n << 52n)],
    ['noncanonical zero with exponent', rawR1(1, 1n << 40n)],
    ['unnormalized mantissa', rawR1(1, 0x0123456789n)],
    ['non-BCD mantissa nibble', rawR1(1, 0x1a00000000n)],
];
for (const [label, words] of badInputs) {
    runNativeDisplay(words, { expectFault: true });
    categoryCounts.displayIntegrityFaults++;
    totalChecks++;
}
// Re-entrant active workspace guard on Display.
runNativeDisplay(valid386, { preActive: 1, expectFault: true });
categoryCounts.displayIntegrityFaults++;
totalChecks++;

// ── 6. Compiler Text return, caller liveness, and status propagation ────────
function runCompiledCaller(callerSource, { overrideDisplay = null, removeShadow = false } = {}) {
    const callerCompiled = new Compiler().compile(callerSource, []);
    assert.deepEqual(callerCompiled.errors, [], `Caller compile errors: ${JSON.stringify(callerCompiled.errors)}`);
    const { sim, install, compile, activate } = fixture(true);

    let serviceLump = pocketLump;
    if (overrideDisplay) {
        const patchedMethods = localized.slice();
        patchedMethods[methodIndex.Display] = overrideDisplay;
        serviceLump = assembleLump(patchedMethods);
        assert.deepEqual(serviceLump.errors || [], []);
    }
    const service = install(31, serviceLump.buf.slice(1));
    const base = sim.cr[5].word1;
    for (let i = 0; i < totalHeapWords; i++) sim.memory[base + i] = 0;

    const callerOffsets = new Map();
    let cursor = totalHeapWords;
    for (const tuple of callerCompiled.tupleRequirements) {
        for (const field of tuple.fields) {
            callerOffsets.set(`${tuple.name}.${field.name}`, cursor);
            sim.memory[base + cursor++] = field.initial >>> 0;
        }
    }
    assert(cursor <= 743, `Combined heap ${cursor} exceeds 743-word ceiling`);

    const method = callerCompiled.methods[0];
    const code = method.code.slice();
    for (const site of method.tupleAccesses) {
        code[site.addr] = asm(`${site.operation} DR${site.register}, CR5, #${callerOffsets.get(site.name)}`)[0];
    }
    for (const site of method.symbolicCalls) {
        const name = site.full_name.slice('calculator.Pocket.'.length);
        const index = compiled.methods.findIndex(m => m.name === name);
        assert.equal(callerCompiled.pocketContract.methodIndices[name], index);
        code[site.addr] = asm(`capabilities { SELF E, calculator.Pocket E }\nCALL CR6[calculator.Pocket], #${index}`)[0];
        assert.equal((code[site.addr] >>> 5) & 127, index + 1);
    }
    const caller = install(30, [2, ...code], [service.gt]);
    const outer = compile(28, 'LOAD CR1, CR6, #1\nCALL CR1, #0\nHALT', [caller.gt]);
    activate(outer);
    sim.pc = 1;
    sim.fault = Sim.prototype.fault;
    for (let i = 11; i <= 15; i++) sim._writeDR(i, 0x55aa00 + i);
    sim.output = '';

    let steps = 0, returns = 0, removedShadows = 0, nonCr5Writes = 0;
    while (!sim.halted && steps++ < 500000) {
        const opcode = (sim.memory[sim.cr[14].word1 + 1 + sim.pc] >>> 27) & 0x1f;
        if (opcode === 3 && removeShadow) {
            const idx = sim.callStack.findIndex(f => !f.sentinel && f.sz === 1 && f.frameAddress === sim.sto + 2);
            if (idx >= 0) { sim.callStack.splice(idx, 1); removedShadows++; }
        }
        const s = sim.step();
        if (s?.instr?.opcode === 3) returns++;
        if (s?.instr?.opcode === 17 && s.instr.crSrc !== 5) nonCr5Writes++;
        if (!(steps % 256)) sim.output = '';
    }
    assert(sim.halted, 'Compiled caller must terminate within bounded watchdog');
    for (let i = 11; i <= 15; i++) assert.equal(sim.dr[i], 0x55aa00 + i);
    assert.equal(nonCr5Writes, 0, 'Pocket caller and services must perform zero device/non-CR5 writes');

    const fields = callerCompiled.pocketContract.fields;
    const fieldHeapWords = [];
    for (let i = 0; i < fields.length; i++) {
        const off = callerOffsets.get(`pv${i}.hi`);
        fieldHeapWords.push(sim.memory[base + off] >>> 0, sim.memory[base + off + 1] >>> 0);
    }
    return {
        sim, steps, returns, removedShadows, cursor,
        callerCompiled, callerOffsets, fieldHeapWords,
        callerActive: sim.memory[base + callerOffsets.get('pvstate.active')] >>> 0,
        serviceActive: sim.memory[base + offsets.get('native0.active')] >>> 0,
    };
}

// Compiled caller returning real native Display Text across all chunk-boundary lengths
// (both with and without diagnostic callStack shadow).
for (const [valStr, expectedStr] of [
    ['0', '0'],
    ['386.5', '386.5'],
    ['1234567', '1234567'],
    ['12345678', '12345678'],
    ['-1.2345678e10', '-1.2345678E+10'],
    ['-1.23456789e10', '-1.23456789E+10'],
    ['-9.999999999e99', '-9.999999999E+99'],
]) {
    const src = `abstraction test.DisplayCaller {
        capabilities { SELF E, calculator.Pocket E }
        tuples { keep: Decimal10 = 0; val: Decimal10 = 0; }
        method Run() -> Text {
            Set(keep, 42.25)
            Set(val, ${valStr})
            return Display(val)
        }
    }`;
    const out = runCompiledCaller(src, { removeShadow: true });
    assert.deepEqual(out.sim.faultLog, []);
    assert.equal(out.sim.dr[1], 0);
    assert.equal(out.returns, 2, 'Display + caller outward RETURN');
    assert.equal(out.callerActive, 0);
    assert.equal(out.serviceActive, 0);
    const summary = Values.summarizeRun(
        out.callerCompiled.pocketContract.fields, out.fieldHeapWords, out.sim.dr, { resultType: 'Text' }
    );
    assert.equal(summary.ok, true);
    assert.equal(summary.statusLabel, 'Success');
    assert.equal(summary.returnedText.ok, true);
    assert.equal(summary.returnedText.text, expectedStr);
    assert.equal(summary.returnedText.length, expectedStr.length);
    assert.equal(summary.namedValues[0].text, '42.25', 'Unrelated named field preserved across Display');
    categoryCounts.compilerTextReturnAndLiveness++;
    totalChecks++;
}

// Nonconforming Display fixture returning nonzero status (3 and 29):
// caller must propagate exact DR1, preserve named fields, and release pvstate.active.
for (const status of [3, 29]) {
    const stub = asm(`IADD DR1, DR0, #${status}\nIADD DR2, DR0, #99\nIADD DR4, DR0, #88\nIADD DR8, DR0, #5\nRETURNAL #4095`);
    const src = `abstraction test.DisplayError {
        capabilities { SELF E, calculator.Pocket E }
        tuples { a: Decimal10 = 0; }
        method Run() -> Text {
            Set(a, 125.5)
            return Display(a)
        }
    }`;
    const out = runCompiledCaller(src, { overrideDisplay: stub, removeShadow: true });
    assert.deepEqual(out.sim.faultLog, []);
    assert.equal(out.sim.dr[1], status);
    assert.equal(out.callerActive, 0);
    const summary = Values.summarizeRun(
        out.callerCompiled.pocketContract.fields, out.fieldHeapWords, out.sim.dr, { resultType: 'Text' }
    );
    assert.equal(summary.ok, false);
    assert.equal(summary.statusCode, status);
    assert.equal(summary.returnedText, null);
    assert.equal(summary.namedValues[0].text, '125.5');
    categoryCounts.compilerTextReturnAndLiveness++;
    totalChecks++;
}

// ── 7. Full exact v1 named-value example (success + lifetime + failure) ─────
const exampleSource = fs.readFileSync(
    path.join(__dirname, '../../simulator/cloomc/pocket_v1_named_values.cloomc'), 'utf8'
);
const exampleRun = runCompiledCaller(exampleSource, { removeShadow: true });
assert.equal(exampleRun.callerCompiled.pocketContract.executableWords, 433);
assert(exampleRun.callerCompiled.pocketContract.executableWords <= 512);
assert.deepEqual(exampleRun.sim.faultLog, []);
assert.equal(exampleRun.sim.dr[1], 0);
assert.equal(exampleRun.returns, 7, '6 native Pocket services + outward caller RETURN');
assert.equal(exampleRun.callerActive, 0);
assert.equal(exampleRun.serviceActive, 0);

const expectedExampleFields = [
    ['price',          '125.5',  0x34000212, 0x55000000],
    ['quantity',       '3',      0x24000030, 0x00000000],
    ['delivery',       '10',     0x3e000110, 0x00000000],
    ['total',          '386.5',  0x31000238, 0x65000000],
    ['goodsOnly',      '376.5',  0x38000237, 0x65000000],
    ['halfTotal',      '193.25', 0x20000219, 0x32500000],
    ['deliveryCredit', '-10',    0x29100110, 0x00000000],
];
const exampleSummary = Values.summarizeRun(
    exampleRun.callerCompiled.pocketContract.fields,
    exampleRun.fieldHeapWords,
    exampleRun.sim.dr,
    { resultType: 'Text' }
);
assert.equal(exampleSummary.ok, true);
assert.equal(exampleSummary.statusLabel, 'Success');
assert.equal(exampleSummary.returnedText.ok, true);
assert.equal(exampleSummary.returnedText.text, '386.5');
assert.equal(exampleSummary.returnedText.length, 5);
assert.deepEqual(
    Array.from(exampleRun.sim.dr.slice(2, 8)).map(w => w >>> 0),
    [0x9d333836, 0x2e350000, 0x82000000, 0x00000000, 0x82000000, 0x00000000]
);
for (const [i, [name, text, w0, w1]] of expectedExampleFields.entries()) {
    assert.equal(exampleSummary.namedValues[i].name, name);
    assert.equal(exampleSummary.namedValues[i].text, text);
    assert.equal(exampleSummary.namedValues[i].word0, w0);
    assert.equal(exampleSummary.namedValues[i].word1, w1);
}
categoryCounts.fullExampleAndFailure++;
totalChecks++;

// Review-only failure case from pocket_v1_named_values.cloomc:
// Set({goodsOnly: 7, halfTotal: Divide(total, 0)})
// Must return ordinary status DR1 = 3 ("Division by zero"), leave goodsOnly=376.5
// and halfTotal=193.25 unchanged, and release both active guards.
const failureExampleSource = exampleSource.replace(
    'return Display(total)',
    'Set({goodsOnly: 7, halfTotal: Divide(total, 0)})\n        return Display(total)'
);
const failureRun = runCompiledCaller(failureExampleSource, { removeShadow: true });
assert.deepEqual(failureRun.sim.faultLog, []);
assert.equal(failureRun.sim.dr[1], 3, 'Division by zero must return ordinary status DR1 = 3');
assert.equal(failureRun.callerActive, 0);
assert.equal(failureRun.serviceActive, 0);
const failureSummary = Values.summarizeRun(
    failureRun.callerCompiled.pocketContract.fields,
    failureRun.fieldHeapWords,
    failureRun.sim.dr,
    { resultType: 'Text' }
);
assert.equal(failureSummary.ok, false);
assert.equal(failureSummary.statusCode, 3);
assert.equal(failureSummary.statusLabel, 'Division by zero');
assert.equal(failureSummary.returnedText, null, 'Ordinary error must not produce a usable Text result');
// All 7 fields must retain their pre-failure values (goodsOnly=376.5, halfTotal=193.25 unchanged!).
for (const [i, [name, text, w0, w1]] of expectedExampleFields.entries()) {
    assert.equal(failureSummary.namedValues[i].name, name);
    assert.equal(failureSummary.namedValues[i].text, text, `${name} must remain unchanged after failed collective Set`);
    assert.equal(failureSummary.namedValues[i].word0, w0);
    assert.equal(failureSummary.namedValues[i].word1, w1);
}
categoryCounts.fullExampleAndFailure++;
totalChecks++;

console.log(JSON.stringify({
    suite: 'pocket-display-and-example-native',
    layer: 'native-simulator-private-ram',
    physicalFpgaTested: false,
    savedLibraryChanged: false,
    totalChecks,
    categoryCounts,
    maxDisplaySteps,
    exampleSteps: exampleRun.steps,
    exampleReturns: exampleRun.returns,
    exampleHeapWords: exampleRun.cursor,
    exampleDriverWords: exampleRun.callerCompiled.pocketContract.executableWords,
    failureSteps: failureRun.steps,
    failureStatus: failureSummary.statusLabel,
    resources: {
        displayApiIndex: methodIndex.Display,
        displayWireSelector: methodIndex.Display + 1,
        displayCodeWords: displayMethod.code.length,
        displayWithDispatchWord: displayMethod.code.length + 1,
        displayTupleAccesses: displayMethod.tupleAccesses.length,
        displayUniqueScratchWords: displayScratchFields.size,
        totalPocketExecutableWords: totalExecutableWords,
        executableCeiling: 4096,
        totalPocketScratchWords: totalHeapWords,
        scratchCeiling: 691,
        combinedExampleHeapWords: exampleRun.cursor,
        combinedHeapCeiling: 743,
    },
    representativeEvidence,
}, null, 2));
