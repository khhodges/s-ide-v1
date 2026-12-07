'use strict';

// RETURN shadow independence plus retained legacy caller-convention risks.
// Deliberately clobbering stand-ins are NOT saved-service qualification.
// No production method overrides, saved artifacts, server imports or board I/O.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const {test} = require('node:test');
const {fixture, checkContext} = require('./cr6_contract_fixture');
const {program} = require('./probe_pocket_return');
const Compiler = require('../../simulator/cloomc_compiler');
const Assembler = require('../../simulator/assembler');

function assemble(source) {
    const result = new Assembler().assemble(source);
    assert.deepEqual(result.errors, []);
    return Array.from(result.words);
}

// Deliberately caller-clobbered Add fixture, NOT the saved Abacus implementation.
// The PetName frontend has no clobber metadata injected for this substitution.
const clobberingAdd = assemble([
    ...Array.from({length: 7}, (_, i) => `IADD DR${i + 4}, DR0, #${704 + i}`),
    'IADD DR1, DR1, DR2',
    'RETURNAL #4095',
].join('\n'));
assert.equal(clobberingAdd.at(-1), 0x1f000fff);

function digest(words) {
    return crypto.createHash('sha256')
        .update(Buffer.from(words.buffer, words.byteOffset, words.byteLength))
        .digest('hex');
}

function execute(body, calleeWords, removeShadow) {
    const {sim, install, activate} = fixture(true);
    const callee = install(31, [2, ...calleeWords]);
    const caller = install(30, [2, ...body], [callee.gt]);
    for (const [domain, words] of [[caller, body], [callee, calleeWords]]) {
        assert.deepEqual(Array.from(sim.memory.slice(domain.base + 2,
            domain.base + 2 + words.length)), words);
    }
    activate(caller);
    sim.pc = 1;
    const snapshot = () => ({
        dr: Array.from(sim.dr),
        cr: sim.cr.map(c => [c.word0, c.word1, c.word2, c.word3, c.m]),
        flags: {...sim.flags}, pc: sim.pc, sto: sim.sto,
        memory_sha256: digest(sim.memory),
    });
    const beforeCalls = [], beforeReturns = [];
    const executed = [];
    let calls = 0, returns = 0, removed = 0;
    for (let steps = 0; steps < 512; steps++) {
        assert(!sim.halted, 'unexpected halt before caller continuation');
        const base = sim.cr[14].word1;
        if (base === caller.base && sim.pc === body.length) {
            checkContext(sim, caller);
            assert.equal(calls, returns);
            assert(calls > 0);
            assert.equal(removed, removeShadow ? calls : 0);
            assert.equal(sim.callStack.length, 1, 'only original root shadow remains');
            const after = snapshot();
            const before = beforeCalls.at(-1);
            for (const cr of [5, 6])
                assert.deepEqual(after.cr[cr], before.cr[cr]);
            assert.deepEqual(after.flags, before.flags);
            assert.equal(after.sto, before.sto);
            assert.equal(sim.dr[0], 0);
            assert.equal(sim.faultLog.length, 0);
            return {beforeCalls, beforeReturns, after, calls, returns, removed, executed};
        }
        if (base === callee.base && sim.pc === calleeWords.length) {
            const before = snapshot();
            beforeReturns.push(before);
            if (removeShadow) {
                const frameAddress = sim.sto + 2;
                const index = sim.callStack.findIndex(f =>
                    !f.sentinel && f.sz === 1 && f.frameAddress === frameAddress);
                assert(index >= 0, 'matching diagnostic CALL frame exists');
                // Only remove the JS shadow. Protected Thread words, live
                // registers, flags, STO and execution code must stay identical.
                sim.callStack.splice(index, 1);
                removed++;
                assert.deepEqual(snapshot(), before);
            }
        }
        const word = sim.memory[base + 1 + sim.pc] >>> 0;
        if ((word >>> 27) === 2) beforeCalls.push(snapshot());
        executed.push(word);
        const result = sim.step();
        assert(result && !result.skipped, 'every target instruction must execute');
        if (result.instr?.opcode === 2) calls++;
        if (result.instr?.opcode === 3) returns++;
    }
    throw new Error('finite observation budget exhausted');
}

test('protected RETURN result is independent of diagnostic shadow presence', () => {
    const present = execute(program.caller, program.callee, false);
    const absent = execute(program.caller, program.callee, true);
    assert.deepEqual(present.beforeReturns[0], absent.beforeReturns[0],
        'same complete RAM and architectural state immediately before RETURN');
    assert.deepEqual(present.executed, absent.executed);
    assert.deepEqual(present.after.dr.slice(1, 11),
        Array.from({length: 10}, (_, i) => 201 + i));
    assert.deepEqual(absent.after.dr.slice(1, 11),
        Array.from({length: 10}, (_, i) => 201 + i));
    // Apart from the DR result/write-through homes, the continuation and its
    // restored authority/control context are identical.
    for (const key of ['cr', 'flags', 'pc', 'sto'])
        assert.deepEqual(present.after[key], absent.after[key]);
    console.log(JSON.stringify({
        case: 'protected-return-shadow', qualified: false,
        before_return_memory_sha256: present.beforeReturns[0].memory_sha256,
        shadow_present: present.after.dr.slice(1, 11),
        shadow_absent: absent.after.dr.slice(1, 11),
        same_executed_words: true, fault: null,
    }));
});

const cases = [
    {name: 'named local across one call', source:
        'keep = 37\nanswer = 2 + 3\nIADD DR3, DR0, keep',
        retained: 'keep', expectedRetained: 37, expectedAnswer: 5,
        absentAnswer: 5, calls: 1},
    {name: 'previous result across a later call', source:
        'prior = 2 + 3\nanswer = 7 + 11\nIADD DR3, DR0, prior',
        retained: 'prior', expectedRetained: 5, expectedAnswer: 18,
        absentAnswer: 18, calls: 2},
    {name: 'nested expression with a live local', source:
        'keep = 37\nanswer = (2 + 3) + (7 + 11)\nIADD DR3, DR0, keep',
        retained: 'keep', expectedRetained: 37, expectedAnswer: 23,
        absentAnswer: 722, calls: 3},
];

for (const item of cases) {
    test(`PetName preservation dependency: ${item.name}`, () => {
        // Lower-level frontend only, not public compiler admission. The exact
        // generated body is installed unchanged in both disposable copies.
        const compiled = new Compiler().compilePetName(item.source, []);
        assert.deepEqual(compiled.errors, []);
        assert.deepEqual(compiled._neededCaps.map(c => c.name), ['Abacus']);
        const body = compiled.methods[0].code;
        assert.equal(body.at(-1), 0, 'stop before the frontend terminal HALT');
        const present = execute(body, clobberingAdd, false);
        const absent = execute(body, clobberingAdd, true);
        assert.equal(present.calls, item.calls);
        assert.equal(absent.calls, item.calls);
        const regFor = name => {
            const entry = Object.entries(compiled._petNameDR)
                .find(([, petName]) => petName === name);
            assert(entry, `missing compiled register for ${name}`);
            return Number(entry[0]);
        };
        // The deliberately incompatible legacy caller/callee convention is
        // still exposed, but never concealed by diagnostic host restoration.
        assert.equal(present.after.dr[regFor(item.retained)], 705);
        assert.equal(present.after.dr[3], 705);
        assert.equal(present.after.dr[regFor('answer')], item.absentAnswer);
        assert.equal(absent.after.dr[regFor(item.retained)], 705);
        assert.equal(absent.after.dr[3], 705);
        assert.equal(absent.after.dr[regFor('answer')], item.absentAnswer);
        assert.deepEqual(present.beforeReturns[0], absent.beforeReturns[0]);
        assert.deepEqual(present.executed, absent.executed);
        console.log(JSON.stringify({
            case: item.name, qualified: false, source: item.source,
            caller_words_sha256: digest(Uint32Array.from(body)),
            calls: item.calls, expected_retained: item.expectedRetained,
            shadow_present_retained: present.after.dr[regFor(item.retained)],
            shadow_absent_retained: absent.after.dr[regFor(item.retained)],
            expected_answer: item.expectedAnswer,
            shadow_present_answer: present.after.dr[regFor('answer')],
            shadow_absent_answer: absent.after.dr[regFor('answer')],
            target: 'disposable caller-clobbered Add, not saved Abacus',
            public_compiler_admission_tested: false, physical_fpga_tested: false,
        }));
    });
}
