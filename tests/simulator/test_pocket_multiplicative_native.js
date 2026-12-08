'use strict';
// Native simulator execution suite for Pocket Multiply and Divide.
// Private simulator RAM only: real E-authorized CALL/RETURN and native faults.
// Independent BigInt exact-rational oracle is TEST ONLY, never served to the CM.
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

const MULTIPLICATIVE_METHODS = ['Multiply', 'Divide'];
const methodIndex = Object.fromEntries(compiled.methods.map((m, i) => [m.name, i]));
assert.deepEqual(
    MULTIPLICATIVE_METHODS.map(name => methodIndex[name]),
    [2, 3],
    'Public API indices must match the approved Pocket v1 contract (Multiply=2, Divide=3)'
);

const totalExecutableWords = compiled.methods.reduce((sum, m) => sum + m.code.length + 1, 0);
assert(totalExecutableWords <= 4096, `${totalExecutableWords} exceeds 4,096-word ceiling`);

// Measure per-method executable words and unique scalar scratch words for Multiply/Divide.
const perMethod = {};
const multiplicativeScratchFields = new Set();
for (const name of MULTIPLICATIVE_METHODS) {
    const m = compiled.methods[methodIndex[name]];
    const fields = new Set(m.tupleAccesses.map(a => a.name));
    for (const f of fields) multiplicativeScratchFields.add(f);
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

// Independent exact-rational BigInt oracle for Multiply and Divide.
const pow10 = n => 10n ** BigInt(n);
function decimalReference(op, aStr, bStr) {
    const x = Codec.decode(Values.literal(aStr), 1).value;
    const y = Codec.decode(Values.literal(bStr), 1).value;
    const am = x.mantissa * (x.negative ? -1n : 1n);
    const bm = y.mantissa * (y.negative ? -1n : 1n);
    let n, d = 1n, q;
    if (op === 'Multiply') {
        n = am * bm;
        q = x.exponent + y.exponent - 18;
    } else if (op === 'Divide') {
        if (bm === 0n) return { status: 3 };
        n = am;
        d = bm;
        q = x.exponent - y.exponent;
    } else {
        throw new Error(`Unsupported op: ${op}`);
    }
    if (d < 0n) { d = -d; n = -n; }
    const negative = n < 0n;
    if (negative) n = -n;
    if (n === 0n) {
        return { status: 0, words: Codec.encodeDecimal({ negative: false, mantissa: 0n, exponent: 0 }) };
    }
    let exponent = n.toString().length - d.toString().length + q;
    const cmp = e => (q - e >= 0 ? n * pow10(q - e) >= d : n >= d * pow10(e - q));
    while (!cmp(exponent)) exponent--;
    while (cmp(exponent + 1)) exponent++;
    const scale = q + 9 - exponent;
    const numerator = n * (scale >= 0 ? pow10(scale) : 1n);
    const denominator = d * (scale < 0 ? pow10(-scale) : 1n);
    let mantissa = numerator / denominator;
    const rem = numerator % denominator;
    if (rem * 2n > denominator || (rem * 2n === denominator && (mantissa % 2n === 1n))) {
        mantissa++;
    }
    if (mantissa === 10000000000n) {
        mantissa /= 10n;
        exponent++;
    }
    if (exponent > 99) return { status: 4 };
    if (exponent < -99) return { status: 5 };
    return { status: 0, words: Codec.encodeDecimal({ negative, mantissa, exponent }) };
}

function hex32(w) {
    return '0x' + (w >>> 0).toString(16).padStart(8, '0');
}

// Reusable simulator fixture for direct native service invocation.
function makeDirectRunner() {
    const { sim, install, compile, activate } = fixture(true);
    const service = install(31, lump.buf.slice(1));
    const runners = {};
    for (const name of MULTIPLICATIVE_METHODS) {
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
            const crBefore = structuredClone(sim.cr);
            sim._writeDR(1, 0xdead);
            sim._writeDR(2, aWords[0]);
            sim._writeDR(3, aWords[1]);
            sim._writeDR(4, bWords[0]);
            sim._writeDR(5, bWords[1]);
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
                for (let c = 0; c <= 11; c++) {
                    if (c === 1) continue;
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
const maxStepsByOp = { Multiply: 0, Divide: 0 };
const categoryCounts = {
    exact: 0,
    signed: 0,
    signedZero: 0,
    repeatingQuotients: 0,
    roundingTies: 0,
    extremeExponents: 0,
    rangeFailures: 0,
    zeroDivisor: 0,
    differential: 0,
    callerAndShortCircuit: 0,
    integrityFaults: 0,
};
const sampleVectors = [];

function checkVector(category, op, aStr, bStr, expectedStr, expectedStatus = 0, recordSample = false) {
    const aWords = Values.literal(aStr);
    const bWords = Values.literal(bStr);
    const ref = decimalReference(op, aStr, bStr);
    assert.equal(ref.status, expectedStatus, `oracle status mismatch for ${op}(${aStr}, ${bStr})`);
    if (expectedStatus === 0) {
        assert.deepEqual(ref.words, Values.literal(expectedStr),
            `oracle word mismatch for ${op}(${aStr}, ${bStr}) expected ${expectedStr}`);
    }
    const out = runDirect[op](aWords, bWords);
    maxStepsByOp[op] = Math.max(maxStepsByOp[op], out.steps);
    assert.equal(out.status, expectedStatus, `${op}(${aStr}, ${bStr}) status`);
    if (expectedStatus === 0) {
        assert.deepEqual(out.resultWords, ref.words,
            `${op}(${aStr}, ${bStr}) expected ${expectedStr}`);
        Codec.decode(out.resultWords, 1);
    } else {
        assert.throws(() => Codec.decode(out.resultWords, 1), Codec.TypedValueError,
            `${op}(${aStr}, ${bStr}) error status ${expectedStatus} must not return a usable Decimal10`);
    }
    if (recordSample) {
        sampleVectors.push({
            op, a: aStr, b: bStr,
            expected: expectedStr,
            status: out.status,
            word0: expectedStatus === 0 ? hex32(out.resultWords[0]) : 'N/A',
            word1: expectedStatus === 0 ? hex32(out.resultWords[1]) : 'N/A',
            steps: out.steps,
        });
    }
    categoryCounts[category]++;
    totalChecks++;
}

// 1. Exact products and quotients
for (const [op, a, b, exp, rec] of [
    ['Multiply', '125.5', '3', '376.5', true],
    ['Multiply', '1', '1', '1', false],
    ['Multiply', '10', '10', '100', false],
    ['Multiply', '9999999999', '1', '9999999999', false],
    ['Multiply', '1.25', '0.8', '1', false],
    ['Multiply', '12345', '67890', '838102050', false],
    ['Divide', '386.5', '2', '193.25', true],
    ['Divide', '20', '4', '5', false],
    ['Divide', '1', '8', '0.125', false],
    ['Divide', '1', '16', '0.0625', false],
    ['Divide', '9999999999', '1', '9999999999', false],
    ['Divide', '1000000000', '2', '500000000', false],
]) checkVector('exact', op, a, b, exp, 0, rec);

// 2. Signed combinations (all sign pairings)
for (const [op, a, b, exp] of [
    ['Multiply', '-2', '3', '-6'],
    ['Multiply', '2', '-3', '-6'],
    ['Multiply', '-2', '-3', '6'],
    ['Multiply', '-125.5', '-3', '376.5'],
    ['Divide', '-20', '4', '-5'],
    ['Divide', '20', '-4', '-5'],
    ['Divide', '-20', '-4', '5'],
    ['Divide', '-386.5', '2', '-193.25'],
]) checkVector('signed', op, a, b, exp);

// 3. Signed zero normalization (canonical positive zero 0x32000000, 0x00000000)
for (const [op, a, b, rec] of [
    ['Multiply', '0', '0', false],
    ['Multiply', '0', '-1', true],
    ['Multiply', '-1', '0', false],
    ['Multiply', '0', '-9.999999999e99', false],
    ['Multiply', '-1e-99', '0', false],
    ['Divide', '0', '1', false],
    ['Divide', '0', '-1', true],
    ['Divide', '0', '-9.999999999e99', false],
    ['Divide', '0', '1e-99', false],
]) checkVector('signedZero', op, a, b, '0', 0, rec);

// 4. Repeating quotients
for (const [a, b, exp, rec] of [
    ['1', '3', '0.3333333333', true],
    ['2', '3', '0.6666666667', true],
    ['-1', '3', '-0.3333333333', false],
    ['-2', '3', '-0.6666666667', false],
    ['1', '7', '0.1428571429', true],
    ['22', '7', '3.142857143', false],
    ['1', '9', '0.1111111111', false],
    ['8', '9', '0.8888888889', false],
    ['1', '6', '0.1666666667', false],
    ['5', '6', '0.8333333333', false],
    ['1', '11', '0.09090909091', false],
    ['1', '13', '0.07692307692', false],
]) checkVector('repeatingQuotients', 'Divide', a, b, exp, 0, rec);

// 5. Rounding ties (round-to-nearest, ties-to-even) for Multiply and Divide
for (const [op, a, b, exp, rec] of [
    // Multiply exact even/odd ties (20-digit product: guard=5, sticky=0)
    ['Multiply', '2.000000001', '5', '10', true],
    ['Multiply', '2.000000003', '5', '10.00000002', true],
    ['Multiply', '-2.000000001', '5', '-10', false],
    ['Multiply', '-2.000000003', '5', '-10.00000002', false],
    // Multiply 19-digit odd tie (1500000001500000000) and tie+sticky on even digit (1500000002500000001)
    ['Multiply', '1.000000001', '1.5', '1.500000002', false],
    ['Multiply', '1.000000001', '1.500000001', '1.500000003', true],
    // Multiply carry past 10 digits on rounding (9.99999999999999999 -> 10)
    ['Multiply', '1.000000001', '9.99999999', '10', true],
    ['Multiply', '9.999999999', '9.999999999', '99.99999998', false],
    // Divide exact even/odd ties (guard=5, remainder=0 -> sticky=0)
    ['Divide', '2.000000001', '2', '1', true],
    ['Divide', '2.000000003', '2', '1.000000002', true],
    ['Divide', '-2.000000001', '2', '-1', false],
    ['Divide', '-2.000000003', '2', '-1.000000002', false],
    // Divide tie + sticky=1 on even last digit (2000000000 / 1999999999 = 1.00000000050000000025...)
    ['Divide', '2000000000', '1999999999', '1.000000001', true],
]) checkVector('roundingTies', op, a, b, exp, 0, rec);

// 6. Extreme exponents & post-rounding underflow rescue
for (const [op, a, b, exp, rec] of [
    ['Multiply', '1e99', '1e-99', '1', false],
    ['Multiply', '9.999999999e99', '1e-99', '9.999999999', false],
    ['Multiply', '1e50', '1e49', '1e99', false],
    ['Multiply', '1e-50', '1e-49', '1e-99', false],
    // Exact product is 9.999999999999999990e-100; post-rounding carry rescues it into 1e-99
    ['Multiply', '1.000000001e-50', '9.99999999e-50', '1e-99', true],
    ['Divide', '1e99', '1e99', '1', false],
    ['Divide', '1e-99', '1e-99', '1', false],
    ['Divide', '9.999999999e49', '1e-50', '9.999999999e99', true],
    ['Divide', '1e-49', '1e50', '1e-99', true],
    ['Divide', '9.999999999e99', '9.999999999e99', '1', false],
]) checkVector('extremeExponents', op, a, b, exp, 0, rec);

// 7. Range failures (overflow status 4, underflow status 5)
for (const [op, a, b, status, rec] of [
    ['Multiply', '9.999999999e99', '10', 4, true],
    ['Multiply', '1e50', '1e50', 4, false],
    ['Multiply', '-9.999999999e99', '10', 4, false],
    // Exact product is 9.999999999999999990e99; post-rounding carry triggers overflow
    ['Multiply', '1.000000001e50', '9.99999999e49', 4, true],
    ['Multiply', '1e-99', '0.1', 5, true],
    ['Multiply', '1e-50', '1e-50', 5, false],
    ['Multiply', '-1e-99', '0.1', 5, false],
    ['Multiply', '1e-99', '1e-99', 5, false],
    ['Divide', '9.999999999e99', '0.1', 4, true],
    ['Divide', '1e99', '1e-99', 4, false],
    ['Divide', '-1e50', '1e-50', 4, false],
    ['Divide', '1e-99', '10', 5, true],
    ['Divide', '1e-99', '1e99', 5, false],
    ['Divide', '1e-99', '1.000000001', 5, false],
    ['Divide', '-1e-49', '1.000000001e50', 5, false],
]) checkVector('rangeFailures', op, a, b, null, status, rec);

// 8. Zero divisor (ordinary numeric error status 3)
for (const [a, rec] of [
    ['1', true],
    ['-1', false],
    ['0', true],
    ['9.999999999e99', false],
    ['1e-99', false],
]) checkVector('zeroDivisor', 'Divide', a, '0', null, 3, rec);

// 9. Deterministic differential comparison against independent exact-rational BigInt oracle
let seed = 0x4162cafe;
function nextRand() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed;
}
function randomDecimal() {
    const m = 1000000000n + (BigInt(nextRand()) * 3n) % 9000000000n;
    const e = Number(nextRand() % 199) - 99;
    return `${nextRand() % 2 ? '-' : ''}${m}e${e - 9}`;
}
for (const [op, count] of [['Multiply', 20], ['Divide', 20]]) {
    for (let i = 0; i < count; i++) {
        const a = randomDecimal();
        const b = randomDecimal();
        const ref = decimalReference(op, a, b);
        const out = runDirect[op](Values.literal(a), Values.literal(b));
        maxStepsByOp[op] = Math.max(maxStepsByOp[op], out.steps);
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

// 10. Caller-owned named values, Set/collective Set preservation, and nested-error short-circuiting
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
    categoryCounts.callerAndShortCircuit++;
    totalChecks++;
}

// 10a. Nested Multiply/Add/Divide success; inputs unchanged.
runCompiledCaller(`
abstraction test.MultiplicativeSuccess {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        price: Decimal10 = 0;
        quantity: Decimal10 = 0;
        delivery: Decimal10 = 0;
        total: Decimal10 = 0;
        halfTotal: Decimal10 = 0;
        third: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ price: 125.5, quantity: 3, delivery: 10 })
        Set(total, Add(Multiply(price, quantity), delivery))
        Set({ halfTotal: Divide(total, 2), third: Divide(1, 3) })
        return Get(total)
    }
}
`, 0, ['125.5', '3', '10', '386.5', '193.25', '0.3333333333']);

// 10b. Individual Set divide-by-zero (status 3): destination unchanged.
runCompiledCaller(`
abstraction test.DivideByZeroIndividualSet {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        total: Decimal10 = 0;
        dest: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ total: 386.5, dest: 42 })
        Set(dest, Divide(total, 0))
        return Get(dest)
    }
}
`, 3, ['386.5', '42']);

// 10c. Collective Set divide-by-zero (status 3): neither destination changes.
runCompiledCaller(`
abstraction test.DivideByZeroCollectiveSet {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        total: Decimal10 = 0;
        goodsOnly: Decimal10 = 0;
        halfTotal: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ total: 386.5, goodsOnly: 376.5, halfTotal: 193.25 })
        Set({ goodsOnly: 7, halfTotal: Divide(total, 0) })
        return Get(goodsOnly)
    }
}
`, 3, ['386.5', '376.5', '193.25']);

// 10d. Individual Set Multiply overflow (status 4): destination unchanged.
runCompiledCaller(`
abstraction test.MultiplyOverflowSet {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        a: Decimal10 = 0;
        dest: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ a: 9.999999999e99, dest: 99 })
        Set(dest, Multiply(a, 10))
        return Get(dest)
    }
}
`, 4, ['9.999999999e99', '99']);

// 10e. Individual Set Divide underflow (status 5): destination unchanged.
runCompiledCaller(`
abstraction test.DivideUnderflowSet {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        a: Decimal10 = 0;
        dest: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ a: 1e-99, dest: 77 })
        Set(dest, Divide(a, 10))
        return Get(dest)
    }
}
`, 5, ['1e-99', '77']);

// 10f. Nested-error short-circuiting inside expression: Divide(a, 0) returns 3 before Multiply(big, big) can return 4.
runCompiledCaller(`
abstraction test.NestedErrorShortCircuit {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        a: Decimal10 = 0;
        big: Decimal10 = 0;
        dest: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ a: 5, big: 1e60, dest: 11 })
        Set(dest, Add(Divide(a, 0), Multiply(big, big)))
        return Get(dest)
    }
}
`, 3, ['5', '1e60', '11']);

// 10g. Collective Set short-circuiting: first RHS Divide(a, 0) returns 3 before second RHS Multiply(big, big) can return 4.
runCompiledCaller(`
abstraction test.CollectiveShortCircuit {
    capabilities { SELF E, calculator.Pocket E }
    tuples {
        a: Decimal10 = 0;
        big: Decimal10 = 0;
        d1: Decimal10 = 0;
        d2: Decimal10 = 0;
    }
    method Run() -> Decimal10 {
        Set({ a: 5, big: 1e60, d1: 13, d2: 17 })
        Set({ d1: Divide(a, 0), d2: Multiply(big, big) })
        return Get(d1)
    }
}
`, 3, ['5', '1e60', '13', '17']);

// 11. Integrity faults: bad CRC, wrong type, noncanonical Decimal10, and re-entrant active workspace.
const validOne = Values.literal('1');
const validZero = Values.literal('0');
const badCrc = [(validOne[0] ^ 1) >>> 0, validOne[1]];
const wrongTypeBinary = Codec.encode(Codec.TYPES.Binary56, 0n);
const wrongTypeEscape = Codec.encode(Codec.TYPES.Escape, 0n);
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
    ['Multiply', badCrc, validOne, { expectFault: true }],
    ['Multiply', validOne, badCrc, { expectFault: true }],
    ['Multiply', wrongTypeBinary, validOne, { expectFault: true }],
    ['Multiply', validOne, wrongTypeEscape, { expectFault: true }],
    ['Multiply', noncanonicalNegZero, validOne, { expectFault: true }],
    ['Multiply', validOne, noncanonicalUnnorm, { expectFault: true }],
    ['Multiply', validOne, validOne, { expectFault: true, preActive: 1 }],
    ['Divide', badCrc, validOne, { expectFault: true }],
    ['Divide', validOne, badCrc, { expectFault: true }],
    ['Divide', badCrc, validZero, { expectFault: true }], // integrity fault precedes divide-by-zero
    ['Divide', wrongTypeBinary, validOne, { expectFault: true }],
    ['Divide', validOne, wrongTypeEscape, { expectFault: true }],
    ['Divide', noncanonicalNegZero, validOne, { expectFault: true }],
    ['Divide', validOne, noncanonicalUnnorm, { expectFault: true }],
    ['Divide', validOne, validOne, { expectFault: true, preActive: 1 }],
]) {
    runDirect[op](aW, bW, opts);
    categoryCounts.integrityFaults++;
    totalChecks++;
}

const summary = {
    suite: 'pocket-multiplicative-native',
    layer: 'native-simulator-private-ram',
    physicalFpgaTested: false,
    savedLibraryChanged: false,
    totalChecks,
    categoryCounts,
    maxStepsByOp,
    maxSteps: Math.max(maxStepsByOp.Multiply, maxStepsByOp.Divide),
    sampleVectors,
    resources: {
        perMethod,
        multiplicativeCodeWords: perMethod.Multiply.codeWords + perMethod.Divide.codeWords,
        multiplicativeWithDispatchWords: perMethod.Multiply.withDispatchWord + perMethod.Divide.withDispatchWord,
        totalPocketExecutableWords: totalExecutableWords,
        executableCeiling: 4096,
        multiplicativeUniqueScratchWords: multiplicativeScratchFields.size,
        totalPocketScratchWords: totalHeapWords,
        scratchCeiling: 691,
        derivedReturnKeepMask: '0xFFF (4095, all 12 caller CRs preserved; zero auxiliary CRs used)',
        drBudget: 'DR1-DR10 clobbered; DR11-DR15 preserved across all returns and faults',
    },
};
console.log(JSON.stringify(summary, null, 2));
