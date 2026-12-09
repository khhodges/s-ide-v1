'use strict';
// Native simulation verifier for exact prepared Pocket Namespace images.
// Exercises:
//   - Full v1 named-value example (example.PocketV1.Calculate) on unmodified
//     prepared ascending-Namespace image bytes.
//   - Direct ordinary-error suite (Divide by zero -> 3, overflow -> 4,
//     underflow -> 5) via real E-authorized CALL into bound calculator.Pocket.
//   - Direct integrity-fault suite (R1_CHECK, R1_TYPE, R1_ENCODING,
//     POCKET_WORKSPACE_ACTIVE) correlated to signed hardfault_sites.
//   - Compiled failure-caller mode (Set({goodsOnly: 7, halfTotal: Divide(total, 0)}))
//     confirming DR1=3 and zero destination mutation.
//
// Private simulator RAM only. Never modifies saved LUMPs, designs, or hardware.

const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const Simulator = require('../../simulator/simulator');
const Values = require('../../simulator/pocket-values');
const Codec = require('../../scripts/r1_value_codec');

const EXPECTED_EXAMPLE_VALUES = [
    ['price', '125.5'],
    ['quantity', '3'],
    ['delivery', '10'],
    ['total', '386.5'],
    ['goodsOnly', '376.5'],
    ['halfTotal', '193.25'],
    ['deliveryCredit', '-10'],
];

function createSimFromImage(record) {
    const bytes = Buffer.alloc(record.words.length * 4);
    record.words.forEach((word, i) => bytes.writeUInt32LE(word >>> 0, i * 4));
    const digest = crypto.createHash('sha256').update(bytes).digest('hex');
    assert.equal(digest, record.imageHash, 'Prepared image bytes must match imageHash');
    const sim = Simulator.fromAscendingNamespaceImage(new Uint32Array(record.words), {
        word0: 0x02000001,
        word1: 0,
        word2: record.slotCount * 4 - 1,
        word3: 0,
        m: 1,
    });
    const thread = sim.readNSEntry(2);
    sim.configureBootFaultEntry({
        root: { ...sim.cr[15] },
        threadGT: sim.createGT(sim.parseNSWord1(thread.word1_limit).gtSeq, 2, {}, 1),
        imageIdentity: record.imageHash,
    });
    sim.beginBoot({ clearNonBootThreads: true, freshThreadSlots: [] });
    // Skip unused UI state-snapshot assembly during headless stepping (no listeners attached).
    sim.getState = () => ({});
    return sim;
}

function readNamedValues(sim, callerRanges) {
    const heapBase = sim.cr[5].word1;
    const rangeByName = new Map(callerRanges.map(r => [r.name, r.offset]));
    const fieldWords = [];
    for (let i = 0; i < EXPECTED_EXAMPLE_VALUES.length; i++) {
        const offset = rangeByName.get('pv' + i);
        assert.notEqual(offset, undefined, `Missing CR5 offset for pv${i}`);
        fieldWords.push(sim.memory[heapBase + offset] >>> 0);
        fieldWords.push(sim.memory[heapBase + offset + 1] >>> 0);
    }
    return fieldWords;
}

function findActiveOffset(ranges, tupleName) {
    const entry = ranges.find(r => r.name === tupleName);
    assert(entry, `Missing tuple range ${tupleName}`);
    if (Array.isArray(entry.fields)) {
        const field = entry.fields.find(f => f.name === 'active');
        if (field && typeof field.offset === 'number') return field.offset;
    }
    // Fallback for flat range schema: active is at field offset 0 of pvstate/native0.
    return entry.offset;
}

function runBootExample(record, { expectOrdinaryError = false } = {}) {
    const sim = createSimFromImage(record);
    let steps = 0;
    let returns = 0;
    while (steps < 500000 && !sim.halted && !sim.faultLog.length) {
        if (sim.bootStep < 3) {
            sim._bootStep();
        } else {
            const s = sim.step();
            if (s?.instr?.opcode === 3) returns++;
        }
        steps++;
        if (!(steps % 256)) sim.output = '';
    }

    const callerList = record.bindingReport.lists.find(l => l.slot === 3);
    const pocketList = record.bindingReport.lists.find(l => l.slot === 4);
    assert(callerList && pocketList, 'Binding report must include slots 3 and 4');

    const fieldWords = readNamedValues(sim, callerList.tuples.ranges);
    const fields = EXPECTED_EXAMPLE_VALUES.map(([name]) => name);
    const summary = Values.summarizeRun(fields, fieldWords, sim.dr, { resultType: 'Text' });

    const heapBase = sim.cr[5].word1;
    const callerActiveOff = findActiveOffset(callerList.tuples.ranges, 'pvstate');
    const pocketActiveOff = findActiveOffset(pocketList.tuples.ranges, 'native0');
    const callerActive = sim.memory[heapBase + callerActiveOff] >>> 0;
    const pocketActive = sim.memory[heapBase + pocketActiveOff] >>> 0;

    // Boot-entry example.PocketV1 returns past Boot.Thread's root sentinel frame
    // after completing all calculator work (STACK_UNDERFLOW on its final RETURNAL).
    const firstFault = sim.faultLog[0] || null;
    assert(firstFault && firstFault.type === 'STACK_UNDERFLOW',
        `Expected root-frame STACK_UNDERFLOW after completion, got ${JSON.stringify(firstFault)}`);
    assert.equal(callerActive, 0, 'Caller active guard must be cleared before return');
    assert.equal(pocketActive, 0, 'Pocket active guard must be cleared before return');

    for (const [i, [name, expectedText]] of EXPECTED_EXAMPLE_VALUES.entries()) {
        assert.equal(summary.namedValues[i].name, name);
        assert.equal(summary.namedValues[i].text, expectedText,
            `${name}: expected ${expectedText}, got ${summary.namedValues[i].text}`);
    }

    if (expectOrdinaryError) {
        assert.equal(sim.dr[1], 3, 'Failure caller must return ordinary status DR1=3 (Division by zero)');
        assert.equal(summary.ok, false);
        assert.equal(summary.statusCode, 3);
        assert.equal(summary.statusLabel, 'Division by zero');
        assert.equal(summary.returnedText, null);
    } else {
        assert.equal(returns, 6, 'Full v1 example must retire 6 native calculator.Pocket RETURNs');
        assert.equal(sim.dr[1], 0, 'Full v1 example must return DR1=0 (Success)');
        assert.equal(summary.ok, true);
        assert.equal(summary.statusLabel, 'Success');
        assert.equal(summary.returnedText.text, '386.5');
        assert.equal(summary.returnedText.length, 5);
    }

    return {
        imageHash: record.imageHash,
        steps,
        returns,
        dr1: sim.dr[1] >>> 0,
        statusLabel: summary.statusLabel,
        displayText: summary.returnedText ? summary.returnedText.text : null,
        namedValues: summary.namedValues.map(v => ({ name: v.name, text: v.text })),
        callerActive,
        pocketActive,
        bootReturnFault: {
            type: firstFault.type,
            slot: firstFault.faultingAbstractionSlot,
            pc: firstFault.pc,
        },
    };
}

function runDirectPocketProbe(record, {
    label,
    methodName,
    methodIndex,
    aWords,
    bWords = null,
    preActive = 0,
    expectStatus = 0,
    expectFaultReason = null,
    hardfaultSites = [],
}) {
    const sim = createSimFromImage(record);
    while (sim.bootStep < 3 && !sim.halted && !sim.faultLog.length) {
        sim._bootStep();
    }
    assert.equal(sim.bootStep, 3, 'Boot must reach NS[3] entry cleanly');
    assert.deepEqual(sim.faultLog, [], 'Boot must have zero faults before probe');

    const pocketList = record.bindingReport.lists.find(l => l.slot === 4);
    const pocketActiveOff = findActiveOffset(pocketList.tuples.ranges, 'native0');
    const heapBase = sim.cr[5].word1;
    if (preActive) {
        sim.memory[heapBase + pocketActiveOff] = preActive >>> 0;
    }

    // Load calculator.Pocket's real bound E-GT from NS[3]'s C-list row 1 (CR6[1]).
    // Never hand-craft a local GT: execute real LOAD CR1, CR6, #1 then CALL CR1, #wireSelector.
    // Note: in v2.0 ISA CALL, imm (bits 14..0) holds the 1-based dispatch-table selector (methodIndex + 1).
    const wireSelector = methodIndex + 1;
    const loadWord = ((0 << 27) | (14 << 23) | (1 << 19) | (6 << 15) | (1 << 4)) >>> 0;
    const callWord = ((2 << 27) | (14 << 23) | (1 << 19) | (wireSelector & 0x7FFF)) >>> 0;

    sim._writeDR(2, aWords[0] >>> 0);
    sim._writeDR(3, aWords[1] >>> 0);
    if (bWords) {
        sim._writeDR(4, bWords[0] >>> 0);
        sim._writeDR(5, bWords[1] >>> 0);
    }

    // Step LOAD CR1, CR6, #1 via real simulator instruction execution.
    const loadInstr = sim.decodeInstruction(loadWord);
    sim._execLoad(loadInstr);
    assert.deepEqual(sim.faultLog, [], `${label}: LOAD CR1, CR6, #1 must succeed`);
    assert.equal(sim.cr[1].word0 & 0xFFFF, 4, `${label}: CR6[1] must resolve to NS[4] calculator.Pocket`);

    // Step CALL CR1, #methodIndex via real simulator instruction execution.
    const callInstr = sim.decodeInstruction(callWord);
    sim._execCall(callInstr);
    assert.deepEqual(sim.faultLog, [], `${label}: CALL CR1, #${methodIndex} must enter NS[4]`);
    assert.equal(sim.cr[14].word0 & 0xFFFF, 4, `${label}: active code capability must be NS[4]`);

    let steps = 0;
    let returns = 0;
    while (steps < 200000 && !sim.halted && !sim.faultLog.length) {
        const s = sim.step();
        if (s?.instr?.opcode === 3) {
            returns++;
            // Stop as soon as calculator.Pocket returns cleanly back to NS[3].
            if ((sim.cr[14].word0 & 0xFFFF) === 3) break;
        }
        steps++;
        if (!(steps % 256)) sim.output = '';
    }

    const pocketActiveAfter = sim.memory[heapBase + pocketActiveOff] >>> 0;

    if (expectFaultReason) {
        const fault = sim.faultLog[0];
        assert(fault, `${label}: expected native integrity Hard Fault`);
        assert.equal(fault.type, 'INVALID_OP', `${label}: expected INVALID_OP`);
        assert.equal(fault.faultRawWord >>> 0, 0xF7000000, `${label}: expected 0xF7000000 trap`);
        assert.equal(fault.faultingAbstractionSlot, 4, `${label}: fault must occur in NS[4]`);
        assert.equal(returns, 0, `${label}: integrity fault must retire zero RETURNs`);
        assert.equal(pocketActiveAfter, 1, `${label}: integrity fault must leave active guard set`);
        // Correlate fault PC against calculator.Pocket's signed hardfault_sites.
        // fault.pc is the 0-based code word offset inside NS[4] (header excluded);
        // hardfault_sites.offset is the 1-based LUMP word offset (header included).
        const matchedSite = hardfaultSites.find(
            s => s.method === methodName && s.reason === expectFaultReason &&
                (s.offset === fault.pc || s.offset === fault.pc + 1)
        );
        assert(matchedSite,
            `${label}: fault pc=${fault.pc} not correlated to ${methodName}/${expectFaultReason} in signed hardfault_sites`);
        return {
            label,
            method: methodName,
            kind: 'integrity-fault',
            steps,
            returns,
            faultType: fault.type,
            faultWord: '0x' + (fault.faultRawWord >>> 0).toString(16),
            faultSlot: fault.faultingAbstractionSlot,
            faultPc: fault.pc,
            correlatedReason: matchedSite.reason,
            correlatedSourceLine: matchedSite.sourceLine,
            pocketActiveAfter,
        };
    }

    assert.deepEqual(sim.faultLog, [], `${label}: ordinary error must not Hard Fault`);
    assert.equal(returns, 1, `${label}: must retire exactly one RETURN`);
    assert.equal(sim.dr[1] >>> 0, expectStatus, `${label}: expected DR1=${expectStatus}`);
    assert.equal(pocketActiveAfter, 0, `${label}: ordinary error must release active guard`);
    return {
        label,
        method: methodName,
        kind: 'ordinary-error',
        steps,
        returns,
        dr1: sim.dr[1] >>> 0,
        statusLabel: Values.describeStatus(sim.dr[1] >>> 0),
        pocketActiveAfter,
    };
}

function main() {
    const args = process.argv.slice(2);
    const inputPath = args[0];
    const modeArg = args.find(a => a.startsWith('--mode='));
    const mode = modeArg ? modeArg.slice('--mode='.length) : 'full';
    if (!inputPath) {
        console.error('Usage: node verify_pocket_saved_image.js <image.json> [--mode=full|failure-caller]');
        process.exit(2);
    }
    const record = JSON.parse(fs.readFileSync(inputPath, 'utf8'));

    if (mode === 'failure-caller') {
        const failureCaller = runBootExample(record, { expectOrdinaryError: true });
        console.log(JSON.stringify({ mode, ok: true, failureCaller }, null, 2));
        return;
    }

    const hardfaultSites = record.hardfaultSites || [];
    const example = runBootExample(record, { expectOrdinaryError: false });

    const ordinaryErrors = [
        runDirectPocketProbe(record, {
            label: 'Divide(386.5, 0)',
            methodName: 'Divide',
            methodIndex: 3,
            aWords: Values.literal('386.5'),
            bWords: Values.literal('0'),
            expectStatus: 3,
        }),
        runDirectPocketProbe(record, {
            label: 'Add(9.999999999e99, 1e99)',
            methodName: 'Add',
            methodIndex: 0,
            aWords: Values.literal('9.999999999e99'),
            bWords: Values.literal('1e99'),
            expectStatus: 4,
        }),
        runDirectPocketProbe(record, {
            label: 'Divide(1e-99, 10)',
            methodName: 'Divide',
            methodIndex: 3,
            aWords: Values.literal('1e-99'),
            bWords: Values.literal('10'),
            expectStatus: 5,
        }),
    ];

    const valid386 = Values.literal('386.5');
    const badCrc = [valid386[0], (valid386[1] ^ 1) >>> 0];
    const binary56 = Codec.encode(Codec.TYPES.Binary56, 42n);
    // Construct a noncanonical Decimal10 (mantissa with leading zero while nonzero,
    // valid CRC-5) to exercise R1_ENCODING specifically rather than R1_CHECK.
    const noncanonicalPayload = 5n; // sign=0, exp=0, unnormalized mantissa=0000000005
    let crcRem = ((1n << 56n) | noncanonicalPayload) << 5n;
    for (let bit = 63n; bit >= 5n; bit--) {
        if (crcRem & (1n << bit)) crcRem ^= 0x25n << (bit - 5n);
    }
    const noncanonicalWords = [
        Number((1n << 29n) | (crcRem << 24n) | (noncanonicalPayload >> 32n)) >>> 0,
        Number(noncanonicalPayload & 0xFFFFFFFFn) >>> 0,
    ];

    const integrityFaults = [
        runDirectPocketProbe(record, {
            label: 'Display(386.5 ^ 1) CRC-5 flip',
            methodName: 'Display',
            methodIndex: 5,
            aWords: badCrc,
            expectFaultReason: 'R1_CHECK',
            hardfaultSites,
        }),
        runDirectPocketProbe(record, {
            label: 'Add(Binary56(42), 1) wrong R1 type',
            methodName: 'Add',
            methodIndex: 0,
            aWords: binary56,
            bWords: Values.literal('1'),
            expectFaultReason: 'R1_TYPE',
            hardfaultSites,
        }),
        runDirectPocketProbe(record, {
            label: 'Divide(noncanonical Decimal10, 2)',
            methodName: 'Divide',
            methodIndex: 3,
            aWords: noncanonicalWords,
            bWords: Values.literal('2'),
            expectFaultReason: 'R1_ENCODING',
            hardfaultSites,
        }),
        runDirectPocketProbe(record, {
            label: 'Display(386.5) with native0.active=1',
            methodName: 'Display',
            methodIndex: 5,
            aWords: valid386,
            preActive: 1,
            expectFaultReason: 'POCKET_WORKSPACE_ACTIVE',
            hardfaultSites,
        }),
    ];

    console.log(JSON.stringify({
        mode,
        ok: true,
        example,
        ordinaryErrors,
        integrityFaults,
    }, null, 2));
}

main();
