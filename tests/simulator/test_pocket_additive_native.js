'use strict';
// Native simulator execution suite for Pocket Add, Subtract and Negate.
// Private simulator RAM only: real E-authorized CALL/RETURN and native faults.
// Independent BigInt decimal oracle is TEST ONLY, never served to the CM.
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

const ADDITIVE_METHODS = ['Add', 'Subtract', 'Negate'];
const methodIndex = Object.fromEntries(compiled.methods.map((m, i) => [m.name, i]));
assert.deepEqual(
    ADDITIVE_METHODS.map(name => methodIndex[name]),
    [0, 1, 4],
    'Public API indices must match the approved Pocket v1 contract (Add=0, Subtract=1, Negate=4)'
);

const totalExecutableWords = compiled.methods.reduce((sum, m) => sum + m.code.length + 1, 0);
assert(totalExecutableWords <= 4096, `${totalExecutableWords} exceeds 4,096-word ceiling`);

// Measure per-method executable words and unique scalar scratch words for Add/Subtract/Negate.
const perMethod = {};
const additiveScratchFields = new Set();
for (const name of ADDITIVE_METHODS) {
    const m = compiled.methods[methodIndex[name]];
    const fields = new Set(m.tupleAccesses.map(a => a.name));
    for (const f of fields) additiveScratchFields.add(f);
    // Verify derived RETURN keep mask: zero auxiliary CRs touched -> RETURNAL #4095 (0xFFF).
    const returnWords = m.code.filter(w => ((w >>> 27) & 0x1f) === 3);
    assert(returnWords.includes(0x1f000fff),
        `${name} must emit RETURNAL #4095 (0x1f000fff, all 12 caller CRs preserved)`);
    perMethod[name] = {
        apiIndex: methodIndex[name],
        wireSelector: methodIndex[name] + 1,
        codeWords: m.code.length,
        withDispatchWord: m.code.length + 1,
        tupleAccesses: m.tupleAccesses.length,
        uniqueScratchWords: fields.size,
    };
}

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
const lump = assembleLump(localized);
assert.deepEqual(lump.errors || [], []);

// Independent exact BigInt decimal oracle for Add, Subtract and Negate.
const pow10 = n => 10n ** BigInt(n);
function decimalReference(op, aStr, bStr) {
    const x = Codec.decode(Values.literal(aStr), 1).value;
    if (op === 'Negate') {
        if (x.mantissa === 0n) {
            return { status: 0, words: Codec.encodeDecimal({ negative: false, mantissa: 0n, exponent: 0 }) };
        }
        return {
            status: 0,
            words: Codec.encodeDecimal({ negative: !x.negative, mantissa: x.mantissa, exponent: x.exponent }),
        };
    }
    const y = Codec.decode(Values.literal(bStr), 1).value;
    const am = x.mantissa * (x.negative ? -1n : 1n);
    const bm = y.mantissa * (y.negative ? -1n : 1n);
    const q = Math.min(x.exponent, y.exponent) - 9;
    let n = am * pow10(x.exponent - 9 - q) + (op === 'Add' ? bm : -bm) * pow10(y.exponent - 9 - q);
    const negative = n < 0n;
    if (negative) n = -n;
    if (n === 0n) {
        return { status: 0, words: Codec.encodeDecimal({ negative: false, mantissa: 0n, exponent: 0 }) };
    }
    const digits = n.toString();
    let exponent = digits.length - 1 + q;
    if (digits.length <= 10) {
        const mantissa = n * pow10(10 - digits.length);
        if (exponent > 99) return { status: 4 };
        if (exponent < -99) return { status: 5 };
        return { status: 0, words: Codec.encodeDecimal({ negative, mantissa, exponent }) };
    }
    const drop = digits.length - 10;
    const scale = pow10(drop);
    let mantissa = n / scale;
    const rem = n % scale;
    const half = scale / 2n;
    if (rem > half || (rem === half && (mantissa % 2n === 1n))) mantissa++;
    if (mantissa === 10000000000n) {
        mantissa /= 10n;
        exponent++;
    }
    if (exponent > 99) return { status: 4 };
    if (exponent < -99) return { status: 5 };
    return { status: 0, words: Codec.encodeDecimal({ negative, mantissa, exponent }) };
}

// Reusable simulator fixture for direct native service invocation.
function makeDirectRunner() {
    const { sim, install, compile, activate } = fixture(true);
    const service = install(31, lump.buf.slice(1));
    const runners = {};
    for (const name of ADDITIVE_METHODS) {
        const idx = methodIndex[name];
        const caller = compile(30, `LOAD CR1, CR6, #1\nCALL CR1, #${idx}\nHALT`, [service.gt]);
        activate(caller);
        sim.pc = 1;
        sim.fault = Sim.prototype.fault;
        const baseline = {
            memory: sim.memory.slice(),
            cr: structuredClone(sim.cr),
            stack: structuredClone(sim.callStack),
            sto: sim.sto,
        };
        runners[name] = (aWords, bWords, { expectFault = false, preActive = 0 } = {}) => {
            sim.memory.set(baseline.memory);
            sim.cr = structuredClone(baseline.cr);
            sim.callStack = structuredClone(baseline.stack);
            sim.sto = baseline.sto;
            sim.dr.fill(0);
            const heapBase = sim.cr[5].word1;
            const heapLimit = sim.cr[5].word2 + 1;
            // Fill Pocket's scratch region with 0 (except optional preActive), and seed
            // caller-owned region beyond Pocket's scratch with sentinel words to prove preservation.
            for (let i = 0; i < totalHeapWords; i++) sim.memory[heapBase + i] = 0;
            sim.memory[heapBase + offsets.get('native0.active')] = preActive;
            const callerSentinelStart = totalHeapWords;
            const callerSentinelCount = Math.min(32, heapLimit - callerSentinelStart);
            const callerSentinelBefore = [];
            for (let i = 0; i < callerSentinelCount; i++) {
                const v = (0x5a000000 | (i * 0x101 + 7)) >>> 0;
                sim.memory[heapBase + callerSentinelStart + i] = v;
                callerSentinelBefore.push(v);
            }
            // Seed caller CR2..CR4 with distinct tag words to verify RETURN keep-mask preservation.
            const crBefore = structuredClone(sim.cr);
            sim._writeDR(1, 0xdead);
            sim._writeDR(2, aWords[0]);
            sim._writeDR(3, aWords[1]);
            if (bWords) {
                sim._writeDR(4, bWords[0]);
                sim._writeDR(5, bWords[1]);
            }
            for (let i = 11; i <= 15; i++) sim._writeDR(i, 0xabc000 + i);
            sim.pc = 1;
            sim.halted = false;
            sim.running = false;
            sim.faultLog = [];
            sim.stepCount = 0;
            sim.output = '';
            let steps = 0, calls = 0, returns = 0;
            const retiredReturnWords = [];
            while (!sim.halted && steps < 500000) {
                const s = sim.step();
                steps++;
                if (s?.instr?.opcode === 2) calls++;
                if (s?.instr?.opcode === 3) {
                    returns++;
                    retiredReturnWords.push((s.instr.raw ?? s.instr.mask) >>> 0);
                }
                if (!(steps % 512)) sim.output = '';
            }
            assert(sim.halted, `${name} exceeded native watchdog`);
            assert.equal(calls, 1, `${name} must execute actual CALL`);
            for (const rw of retiredReturnWords) {
                assert.equal(rw, 0x1f000fff, `${name} retired RETURN must be RETURNAL #4095 (0x1f000fff)`);
            }
            for (let i = 11; i <= 15; i++) {
                assert.equal(sim.dr[i], 0xabc000 + i, `${name} clobbered DR${i}`);
            }
            assert.deepEqual(
                Array.from(sim.memory.slice(heapBase + callerSentinelStart, heapBase + callerSentinelStart + callerSentinelCount)),
                callerSentinelBefore,
                `${name} overwrote caller-owned CR5 heap outside Pocket scratch`
            );
            assert.equal(sim.cr[5].word0, crBefore[5].word0, `${name} altered CR5`);
            if (expectFault) {
                assert.equal(returns, 0, `${name} fault must not retire RETURN`);
                assert.equal(sim.faultLog.length, 1, `${name} expected single INVALID_OP fault`);
                assert.equal(sim.faultLog[0].type, 'INVALID_OP');
                assert.equal(sim.faultLog[0].faultRawWord, 0xf7000000);
                assert.equal(sim.memory[heapBase + offsets.get('native0.active')], 1,
                    `${name} integrity fault must not unlock active workspace`);
            } else {
                assert.deepEqual(sim.faultLog, [], `${name} unexpected native fault`);
                assert.equal(returns, 1, `${name} must execute actual RETURN`);
                assert.equal(sim.memory[heapBase + offsets.get('native0.active')], 0,
                    `${name} normal return must release active workspace`);
                // Verify caller CR0..CR11 preserved by derived RETURNAL #4095.
                for (let c = 0; c <= 11; c++) {
                    if (c === 1) continue; // caller loaded service GT into CR1 before CALL
                    assert.equal(sim.cr[c].word0, crBefore[c].word0, `${name} did not preserve CR${c}`);
                }
            }
            return {
                status: sim.dr[1],
                resultWords: [sim.dr[2], sim.dr[3]],
                steps,
                fault: sim.faultLog[0] || null,
            };
        };
    }
    return runners;
}

const runDirect = makeDirectRunner();
let totalChecks = 0;
let maxSteps = 0;
const categoryCounts = {
    exact: 0,
    cancellation: 0,
    signed: 0,
    exponentGap: 0,
    roundingTie: 0,
    range: 0,
    negateTotality: 0,
    differential: 0,
    callerPreservation: 0,
    integrityFaults: 0,
};

function checkVector(category, op, aStr, bStr, expectedStr, expectedStatus = 0) {
    const aWords = Values.literal(aStr);
    const bWords = op === 'Negate' ? null : Values.literal(bStr);
    const ref = decimalReference(op, aStr, bStr);
    assert.equal(ref.status, expectedStatus, `oracle status mismatch for ${op}(${aStr}, ${bStr})`);
    if (expectedStatus === 0) {
        assert.deepEqual(ref.words, Values.literal(expectedStr),
            `oracle word mismatch for ${op}(${aStr}, ${bStr}) expected ${expectedStr}`);
    }
    const out = runDirect[op](aWords, bWords);
    maxSteps = Math.max(maxSteps, out.steps);
    assert.equal(out.status, expectedStatus, `${op}(${aStr}, ${bStr}) status`);
    if (expectedStatus === 0) {
        assert.deepEqual(out.resultWords, ref.words,
            `${op}(${aStr}, ${bStr}) expected ${expectedStr}`);
        // Also verify canonical decode succeeds on returned words.
        Codec.decode(out.resultWords, 1);
    } else {
        // Ordinary error must produce no usable Decimal10 result.
        assert.throws(() => Codec.decode(out.resultWords, 1), Codec.TypedValueError,
            `${op}(${aStr}, ${bStr}) error status ${expectedStatus} must not return a usable Decimal10`);
    }
    categoryCounts[category]++;
    totalChecks++;
}

// 1. Exact cases
for (const [op, a, b, exp] of [
    ['Add', '0', '0', '0'],
    ['Add', '0', '125.5', '125.5'],
    ['Add', '125.5', '0', '125.5'],
    ['Add', '125.5', '10', '135.5'],
    ['Add', '9999999999', '1', '1e10'],
    ['Add', '1.23456789', '0.000000009', '1.234567899'],
    ['Subtract', '0', '0', '0'],
    ['Subtract', '125.5', '0', '125.5'],
    ['Subtract', '0', '125.5', '-125.5'],
    ['Subtract', '386.5', '10', '376.5'],
    ['Subtract', '1000000000', '1', '999999999'],
]) checkVector('exact', op, a, b, exp);

// 2. Cancellation cases
for (const [op, a, b, exp] of [
    ['Subtract', '125.5', '125.5', '0'],
    ['Subtract', '-125.5', '-125.5', '0'],
    ['Subtract', '1e99', '1e99', '0'],
    ['Subtract', '1e-99', '1e-99', '0'],
    ['Add', '125.5', '-125.5', '0'],
    ['Add', '1e-99', '-1e-99', '0'],
    ['Subtract', '1.000000001', '1', '1e-9'],
    ['Subtract', '1', '1.000000001', '-1e-9'],
    ['Subtract', '1.000000000e50', '9.999999999e49', '1e40'],
    ['Subtract', '1.000000000e-98', '9.000000000e-99', '1e-99'],
]) checkVector('cancellation', op, a, b, exp);

// 3. Signed cases
for (const [op, a, b, exp] of [
    ['Add', '-2', '-3', '-5'],
    ['Add', '-2', '3', '1'],
    ['Add', '2', '-3', '-1'],
    ['Add', '0', '-1e-99', '-1e-99'],
    ['Subtract', '-2', '3', '-5'],
    ['Subtract', '2', '-3', '5'],
    ['Subtract', '-2', '-3', '1'],
    ['Subtract', '-3', '-2', '-1'],
]) checkVector('signed', op, a, b, exp);

// 4. Exponent-gap cases (including maximum gap 198)
for (const [op, a, b, exp] of [
    ['Add', '1e99', '1e-99', '1e99'],
    ['Add', '1e-99', '1e99', '1e99'],
    ['Subtract', '1e99', '1e-99', '1e99'],
    ['Subtract', '1e-99', '1e99', '-1e99'],
    ['Add', '1e50', '1e41', '1.000000001e50'],
    ['Subtract', '1e50', '1e40', '9.999999999e49'],
]) checkVector('exponentGap', op, a, b, exp);

// 5. Rounding-tie cases (round-to-nearest, ties-to-even)
for (const [op, a, b, exp] of [
    ['Add', '1', '0.0000000005', '1'],                         // even tie -> stay even
    ['Add', '1.000000001', '0.0000000005', '1.000000002'],     // odd tie -> round up to even
    ['Add', '1', '0.0000000005000000001', '1.000000001'],      // tie + sticky -> round up
    ['Add', '1.000000001', '0.0000000004999999999', '1.000000001'], // just below half
    ['Add', '1', '0.0000000006', '1.000000001'],               // above half
    ['Add', '9.999999999', '0.0000000005', '10'],              // tie carry past 10 digits
    ['Add', '-1', '-0.0000000005', '-1'],                      // negative even tie
    ['Add', '-1.000000001', '-0.0000000005', '-1.000000002'],  // negative odd tie
    ['Subtract', '1.000000001', '0.0000000005', '1'],          // sub tie to even (0)
    ['Subtract', '1.000000003', '0.0000000005', '1.000000002'], // sub odd -> down to even (2)
    ['Subtract', '1', '0.00000000005', '1'],                   // sub 0.99999999995 -> tie to even 1.000000000
    ['Subtract', '1', '0.0000000000500000001', '0.9999999999'], // sub > half -> 0.9999999999
    ['Add', '9.999999999e99', '4.999999999e89', '9.999999999e99'], // just below overflow tie
]) checkVector('roundingTie', op, a, b, exp);

// 6. Range cases (overflow status 4, underflow status 5)
for (const [op, a, b, status] of [
    ['Add', '9.999999999e99', '1e90', 4],
    ['Add', '9.999999999e99', '5e89', 4],                      // overflow triggered by ties-to-even rounding
    ['Add', '-9.999999999e99', '-1e90', 4],
    ['Subtract', '9.999999999e99', '-1e90', 4],
    ['Subtract', '1.000000001e-99', '1e-99', 5],               // cancellation underflow to 1e-108
    ['Add', '1e-99', '-1.000000001e-99', 5],                   // negative cancellation underflow
    ['Subtract', '1e-98', '9.999999999e-99', 5],               // cross-exponent cancellation underflow
]) checkVector('range', op, a, b, null, status);

// 7. Negate totality & boundaries
for (const [a, exp] of [
    ['0', '0'],
    ['1', '-1'],
    ['-1', '1'],
    ['125.5', '-125.5'],
    ['-125.5', '125.5'],
    ['9.999999999e99', '-9.999999999e99'],
    ['-9.999999999e99', '9.999999999e99'],
    ['1e-99', '-1e-99'],
    ['-1e-99', '1e-99'],
]) checkVector('negateTotality', 'Negate', a, null, exp);

// 8. Deterministic differential comparison against independent BigInt decimal oracle
let seed = 0x4161cafe;
function nextRand() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed;
}
function randomDecimal() {
    const m = 1000000000n + (BigInt(nextRand()) * 3n) % 9000000000n;
    const e = Number(nextRand() % 199) - 99;
    return `${nextRand() % 2 ? '-' : ''}${m}e${e - 9}`;
}
for (const [op, count] of [['Add', 6], ['Subtract', 6], ['Negate', 6]]) {
    for (let i = 0; i < count; i++) {
        const a = randomDecimal();
        const b = op === 'Negate' ? null : randomDecimal();
        const ref = decimalReference(op, a, b);
        const out = runDirect[op](Values.literal(a), b ? Values.literal(b) : null);
        maxSteps = Math.max(maxSteps, out.steps);
        assert.equal(out.status, ref.status, `diff ${op}(${a}, ${b}) status`);
        if (ref.status === 0) {
            assert.deepEqual(out.resultWords, ref.words, `diff ${op}(${a}, ${b}) words`);
        } else {
            assert.throws(() => Codec.decode(out.resultWords, 1), Codec.TypedValueError);
        }
        categoryCounts.differential++;
        totalChecks++;
    }
}

// 9. Caller-owned named values preservation via compiled Set / collective Set
function runCompiledCaller(callerSource, expectedStatus, expectedFields) {
    const callerRes = new Compiler().compile(callerSource, []);
    assert.deepEqual(callerRes.errors, []);
    const { sim, install, compile, activate } = fixture(true);
    const service = install(31, lump.buf.slice(1));
    const callerOffsets = new Map();
    let cursor = totalHeapWords;
    const base = sim.cr[5].word1;
    for (let i = 0; i < totalHeapWords; i++) sim.memory[base + i] = 0;
    for (const tuple of callerRes.tupleRequirements) {
        for (const field of tuple.fields) {
            callerOffsets.set(`${tuple.name}.${field.name}`, cursor);
            sim.memory[base + cursor++] = field.initial;
        }
    }
    const method = callerRes.methods[0];
    const code = method.code.slice();
    for (const site of method.tupleAccesses) {
        code[site.addr] = asm(`${site.operation} DR${site.register}, CR5, #${callerOffsets.get(site.name)}`)[0];
    }
    for (const site of method.symbolicCalls) {
        const name = site.full_name.slice('calculator.Pocket.'.length);
        const idx = methodIndex[name];
        code[site.addr] = asm(`capabilities { SELF E, calculator.Pocket E }\nCALL CR6[calculator.Pocket], #${idx}`)[0];
    }
    const caller = install(30, [2, ...code], [service.gt]);
    const outer = compile(28, 'LOAD CR1, CR6, #1\nCALL CR1, #0\nHALT', [caller.gt]);
    activate(outer);
    sim.pc = 1;
    sim.fault = Sim.prototype.fault;
    let steps = 0;
    while (!sim.halted && steps++ < 500000) {
        sim.step();
        if (!(steps % 512)) sim.output = '';
    }
    assert(sim.halted, 'compiled caller watchdog');
    assert.deepEqual(sim.faultLog, []);
    assert.equal(sim.dr[1], expectedStatus, 'propagated status');
    for (const [idx, expectedVal] of expectedFields.entries()) {
        const off = callerOffsets.get(`pv${idx}.hi`);
        assert.deepEqual(
            Array.from(sim.memory.slice(base + off, base + off + 2)),
            Values.literal(expectedVal),
            `named field pv${idx} expected ${expectedVal}`
        );
    }
    categoryCounts.callerPreservation++;
    totalChecks++;
}

// 9a. Success: inputs a/b unchanged; sum/diff/neg assigned accurately.
runCompiledCaller(`
abstraction test.AdditiveSuccess {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        a: Decimal10 = 0;
        b: Decimal10 = 0;
        sum: Decimal10 = 0;
        diff: Decimal10 = 0;
        neg: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ a: 125.5, b: 10 })
        Set(sum, Add(a, b))
        Set({ diff: Subtract(Get(a), b), neg: Negate(b) })
        return Get(sum)
    }
}
`, 0, ['125.5', '10', '135.5', '115.5', '-10']);

// 9b. Individual Set overflow (status 4): destination retains prior value, inputs unchanged.
runCompiledCaller(`
abstraction test.AdditiveOverflowPreserve {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        a: Decimal10 = 0;
        b: Decimal10 = 0;
        dest: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ a: 9.999999999e99, b: 5e89, dest: 42 })
        Set(dest, Add(a, b))
        return Get(dest)
    }
}
`, 4, ['9.999999999e99', '5e89', '42']);

// 9c. Collective Set underflow (status 5): neither destination changes when second RHS underflows.
runCompiledCaller(`
abstraction test.AdditiveCollectiveUnderflowPreserve {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        a: Decimal10 = 0;
        b: Decimal10 = 0;
        d1: Decimal10 = 0;
        d2: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ a: 1.000000001e-99, b: 1e-99, d1: 7, d2: 9 })
        Set({ d1: Add(a, b), d2: Subtract(a, b) })
        return Get(d1)
    }
}
`, 5, ['1.000000001e-99', '1e-99', '7', '9']);

// 10. Integrity faults: bad CRC, wrong type, noncanonical Decimal10, and re-entrant active workspace.
const validOne = Values.literal('1');
const badCrc = [(validOne[0] ^ 1) >>> 0, validOne[1]];
const wrongTypeBinary = Codec.encode(Codec.TYPES.Binary56, 0n);
const wrongTypeEscape = Codec.encode(Codec.TYPES.Escape, 0n);
// Manually seal a noncanonical negative-zero Decimal10 (valid CRC, invalid canonical payload).
function sealRaw(type, payload) {
    let rem = ((BigInt(type) << 56n) | payload) << 5n;
    for (let bit = 63n; bit >= 5n; bit--) {
        if (rem & (1n << bit)) rem ^= 0x25n << (bit - 5n);
    }
    return [
        Number((BigInt(type) << 29n) | (rem << 24n) | (payload >> 32n)) >>> 0,
        Number(payload & 0xffffffffn) >>> 0,
    ];
}
const noncanonicalNegZero = sealRaw(1, 1n << 52n);
const noncanonicalUnnorm = sealRaw(1, 1n);

for (const [op, aW, bW, opts] of [
    ['Add', badCrc, validOne, { expectFault: true }],
    ['Add', validOne, badCrc, { expectFault: true }],
    ['Add', wrongTypeBinary, validOne, { expectFault: true }],
    ['Add', validOne, wrongTypeEscape, { expectFault: true }],
    ['Add', noncanonicalNegZero, validOne, { expectFault: true }],
    ['Subtract', badCrc, validOne, { expectFault: true }],
    ['Subtract', validOne, noncanonicalUnnorm, { expectFault: true }],
    ['Negate', badCrc, null, { expectFault: true }],
    ['Negate', wrongTypeEscape, null, { expectFault: true }],
    ['Negate', noncanonicalNegZero, null, { expectFault: true }],
    ['Add', validOne, validOne, { expectFault: true, preActive: 1 }],
    ['Subtract', validOne, validOne, { expectFault: true, preActive: 1 }],
    ['Negate', validOne, null, { expectFault: true, preActive: 1 }],
]) {
    runDirect[op](aW, bW, opts);
    categoryCounts.integrityFaults++;
    totalChecks++;
}

const summary = {
    suite: 'pocket-additive-native',
    layer: 'native-simulator-private-ram',
    physicalFpgaTested: false,
    savedLibraryChanged: false,
    totalChecks,
    categoryCounts,
    maxSteps,
    resources: {
        perMethod,
        additiveCodeWords: perMethod.Add.codeWords + perMethod.Subtract.codeWords + perMethod.Negate.codeWords,
        additiveWithDispatchWords: perMethod.Add.withDispatchWord + perMethod.Subtract.withDispatchWord + perMethod.Negate.withDispatchWord,
        totalPocketExecutableWords: totalExecutableWords,
        executableCeiling: 4096,
        additiveUniqueScratchWords: additiveScratchFields.size,
        totalPocketScratchWords: totalHeapWords,
        scratchCeiling: 691,
        derivedReturnKeepMask: '0xFFF (4095, all 12 caller CRs preserved; zero auxiliary CRs used)',
        drBudget: 'DR1-DR10 clobbered; DR11-DR15 preserved across all returns and faults',
    },
};
console.log(JSON.stringify(summary, null, 2));
