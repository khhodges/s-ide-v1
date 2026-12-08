'use strict';
// Bounded compiler work-in-progress evidence. Service bodies below are explicit
// liveness/status fixtures, NOT implementations of calculator arithmetic.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const Compiler = require('./cloomc_compiler');
const Pocket = require('./pocket-values');
const Native = require('./r1_native');
const Codec = require('../scripts/r1_value_codec');
const Assembler = require('./assembler');
const {assembleLump} = require('./lump_assembler');
const {fixture, Sim} = require('../tests/simulator/cr6_contract_fixture');
const source = body => `abstraction test.Values {
capabilities { SELF E, Pocket E }
tuples { a: Decimal10 = 0; b: Decimal10 = 0; }
method Run() -> Decimal10 { ${body} }
}`;
let checks = 0;
function test(name, fn) { fn(); checks++; console.log('PASS ' + name); }
function frontend(text) {
    const result = new Compiler().compileJS(text, []);
    assert.deepEqual(result.errors, []);
    return result;
}
test('exact compile-time literals and independent codec validation', () => {
    for (const [input, mantissa, exponent] of [
        ['125.50',1255000000n,2], ['1.2345678905',1234567890n,0],
        ['1.2345678915',1234567892n,0], ['9.9999999995',1000000000n,1],
        ['1e-99',1000000000n,-99], ['-0',0n,0],
    ]) {
        const decoded = Codec.decode(Pocket.literal(input), 1);
        assert.equal(decoded.value.mantissa, mantissa);
        assert.equal(decoded.value.exponent, exponent);
    }
    for (const input of ['1e100','1e-100','NaN','1.2x'])
        assert.throws(() => Pocket.literal(input));
});
test('parse both Set forms, Get and pre-assignment expressions', () => {
    const parsed = Pocket.parse(source('Set(a, 2) Set({a: b, b: Get(a)}) return Add(a, Negate(b))'));
    assert.equal(parsed.methods[0].statements.length, 2);
    assert.deepEqual(parsed.methods[0].statements[1].entries.map(e => e.field.name), ['a','b']);
    const result = frontend(source('Set(a, 2) Set({a: b, b: Get(a)}) return Add(a, Negate(b))'));
    assert(result.methods[0].tupleAccesses.length > 0);
    for (const site of result.methods[0].tupleAccesses)
        assert.equal(result.methods[0].code[site.addr], 0xf7000000,
            'portable heap accesses stay unresolved, never guessed CR5 offsets');
    assert.deepEqual(result.methods[0].symbolicCalls.map(c => c.full_name), ['Pocket.Negate','Pocket.Add']);
    assert.equal(result.pocketContract.workspaceWords, 5);
});
test('bare names and Get lower to identical emitted instructions and fresh-context typed zero', () => {
    const bare = frontend(source('return Add(a, b)'));
    const explicit = frontend(source('return Add(Get(a), Get(b))'));
    assert.deepEqual(bare.methods[0].code, explicit.methods[0].code);
    assert.deepEqual(bare.methods[0].tupleAccesses, explicit.methods[0].tupleAccesses);
    assert.deepEqual(bare.methods[0].symbolicCalls, explicit.methods[0].symbolicCalls);
    // Fresh-context declarations initialize to checked Decimal10 zero (0x32000000, 0).
    const fieldReqs = bare.tupleRequirements.filter(t => /^pv\d+$/.test(t.name));
    assert.equal(fieldReqs.length, 2);
    for (const req of fieldReqs) {
        assert.deepEqual(req.fields.map(f => [f.name, f.initial]), [['hi', 0x32000000], ['lo', 0]]);
    }
    // Verify emitted return convention (RETURNAL #4094) and all six method selector encodings.
    const returnWord = new Assembler().assemble('RETURNAL #4094').words[0];
    assert(bare.methods[0].code.includes(returnWord), 'emits exact RETURNAL #4094 keep mask');
    for (const [name, index] of Object.entries(bare.pocketContract.methodIndices)) {
        const callWord = new Assembler().assemble(
            `capabilities { SELF E, calculator.Pocket E }\nCALL CR6[calculator.Pocket], #${index}`).words[0];
        assert.equal((callWord >>> 5) & 0x7f, index + 1, `${name} public index ${index} -> wire selector ${index + 1}`);
    }
});
test('source diagnostics reject duplicates, undeclared names and incompatible types', () => {
    for (const [body, error] of [
        ['Set({a:1,a:2}) return a', /Duplicate Set/],
        ['Set(missing,1) return a', /Unknown declared/],
        ['Set(a,Display(b)) return a', /requires Decimal10/],
        ['return Display(a)', /must produce Decimal10/],
        ['return Add(a)', /Expected ,/],
        ['return Unsupported(a)', /Unsupported Pocket/],
        ['Set(a,1e100) return a', /overflows or underflows/],
    ]) {
        assert.throws(() => Pocket.parse(source(body)), error);
        const compiled = new Compiler().compile(source(body), []);
        assert.deepEqual(compiled.methods, []);
        assert.equal(compiled.source_parse_failed, true);
        assert.equal(compiled.errors.length, 1);
        assert(Number.isInteger(compiled.errors[0].line) && compiled.errors[0].line >= 1);
        assert.match(compiled.errors[0].message, error);
    }
    const nonZeroInit = new Compiler().compile(
        source('return a').replace('a: Decimal10 = 0;', 'a: Decimal10 = 1;'), []);
    assert.deepEqual(nonZeroInit.methods, []);
    assert.match(nonZeroInit.errors[0].message, /initialize to typed zero/);
    const missingDep = new Compiler().compile(
        source('return a').replace('Pocket E', 'Other E'), []);
    assert.deepEqual(missingDep.methods, []);
    assert.match(missingDep.errors[0].message, /explicit Pocket E dependency/);
});
test('compacted example fits while oversized drivers and missing identities still fail', () => {
    const example = fs.readFileSync('simulator/cloomc/pocket_v1_named_values.cloomc','utf8');
    const result = new Compiler().compile(example, []);
    assert.equal(result.pocketContract.executableWords, 433);
    assert(result.pocketContract.executableWords <= 512);
    assert.equal(result.pocketContract.headerWords, 1);
    assert(!result.errors.some(e => e.code === 'POCKET_REVIEW_CEILING'));
    assert.deepEqual(result.errors, [], 'canonical service declaration is admitted without inventing a binding');
    const oversized = new Compiler().compile(example.replace('Set(price, 125.50)',
        Array(25).fill('Set(price, 125.50)').join('\n')), []);
    assert(oversized.errors.some(e => e.code === 'POCKET_REVIEW_CEILING'));
    assert.deepEqual(oversized.methods, [], 'oversize driver is not an executable candidate');
    // A public compile of even a small program still requires real identity.
    assert(new Compiler().compile(source('return a'),[]).errors.some(e => /canonical dot-name/.test(e.message)));
});
function privateRun(body, {failure = 0, corrupt = false, text = null, inlineText = false,
        removeShadow = false, addCases = false, reenter = false} = {}) {
    const result = frontend(text ? source(body).replace('-> Decimal10', '-> Text') : source(body));
    const method = result.methods[0], code = method.code.slice();
    const {sim, install, compile, activate} = fixture(true);
    const asm = text => {
        const out = new Assembler().assemble(text);
        assert.deepEqual(out.errors, []); return out.words;
    };
    // Test-only services: Add returns its FIRST input unchanged; Negate
    // returns typed zero or an injected status. Both trash caller scratch.
    const stub = status => asm(`IADD DR1, DR0, #${status}
IADD DR4, DR0, #99
IADD DR5, DR0, #98
IADD DR6, DR0, #97
IADD DR7, DR0, #96
IADD DR8, DR0, #95
IADD DR9, DR0, #94
IADD DR10, DR0, #93
RETURNAL #4095`);
    const negate = asm(`IADD DR2, DR0, #50
BFINS DR2, DR2, #24, #8
BFINS DR2, DR0, #0, #24
IADD DR3, DR0, #0`).concat(stub(failure));
    const displaySource = text ? [...text.words, text.length].flatMap((value, i) => [
        `IADD DR${i + 2}, DR0, #${value >>> 24}`,
        ...[16,8,0].flatMap(shift => [
            `SHL DR${i + 2}, DR${i + 2}, #8`,
            `IADD DR${i + 2}, DR${i + 2}, #${(value >>> shift) & 255}`,
        ]),
    ]).concat(['IADD DR1, DR0, #0']).join('\n') : '';
    const display = text ? asm(displaySource + '\nRETURNAL #4095') : stub(0);
    const constant = (reg, value) => [
        `IADD DR${reg}, DR0, #${value >>> 24}`,
        ...[16,8,0].flatMap(shift => [`SHL DR${reg}, DR${reg}, #8`,
            `IADD DR${reg}, DR${reg}, #${(value >>> shift) & 255}`]),
    ];
    // Fixed vectors only, NOT native arithmetic implementation. Match BOTH
    // input pairs before returning an independently encoded expected answer.
    const vectors = [[2,3,5],[7,11,18],[5,18,23]];
    const add = addCases ? asm(vectors.flatMap(([a,b,sum], i) => {
        const compare = [a,b].flatMap((n, index) =>
            Pocket.literal(String(n)).flatMap((word, j) => [
                ...constant(9, word), `MCMP DR${2 + index * 2 + j}, DR9`,
                `BRANCHNE vector${i + 1}`,
            ]));
        return [`vector${i}:`, ...compare,
            ...Pocket.literal(String(sum)).flatMap((word, j) => constant(j + 2, word)),
            ...Array.from({length:7}, (_,j) => `IADD DR${j+4}, DR0, #${704+j}`),
            'IADD DR1, DR0, #0', 'RETURNAL #4095'];
    }).concat([`vector${vectors.length}:`, 'HARDFAULT BAD_FIXTURE_INPUT']).join('\n')) :
        reenter ? asm('LOAD CR1, CR6, #1\nCALL CR1, #0\nRETURNAL #4095') : stub(0);
    const services = install(32, assembleLump([add,stub(0),stub(0),stub(0),negate,display]).buf.slice(1),
        reenter ? [0] : []);
    const offsets = new Map();
    let offset = 0;
    // Disposable explicit test layout, independently initialized once. This
    // is not the IDE's preparation path or permission to bind a live design.
    for (const tuple of result.tupleRequirements)
        for (const field of tuple.fields) {
            offsets.set(`${tuple.name}.${field.name}`, offset);
            sim.memory[sim.cr[5].word1 + offset++] = field.initial;
        }
    const base = sim.cr[5].word1;
    if (corrupt) sim.memory[base] ^= 1;
    for (const site of method.tupleAccesses || []) {
        const words = asm(`${site.operation} DR${site.register}, CR5, #${offsets.get(site.name)}`);
        assert.equal(words.length, 1); code[site.addr] = words[0];
    }
    let inlineSite = null;
    for (const site of method.symbolicCalls || []) {
        if (inlineText && site.full_name === 'Pocket.Display') {
            inlineSite = site.addr;
            continue;
        }
        const index = result.pocketContract.methodIndices[site.full_name.split('.')[1]];
        // Compiler-selected symbolic name, resolved ONLY in this fixture.
        assert.equal(site.row, 1);
        const words = asm(`capabilities { SELF E, test.Pocket E }\nCALL CR6[test.Pocket], #${index}`);
        assert.equal(words.length, 1); code[site.addr] = words[0];
        assert.equal((words[0] >>> 5) & 0x7f, index + 1, 'wire selector has exactly one +1');
    }
    if (inlineText) {
        assert.notEqual(inlineSite, null);
        // Explicit native framing UNIT fixture, NOT a Display CALL/RETURN.
        // This isolates framing; a separate real CALL test covers transport.
        const patch = asm([
            ...Array(inlineSite).fill('NOP'), 'BRANCH text_fixture',
            'text_resume:', ...Array(code.length - inlineSite - 1).fill('NOP'),
            'text_fixture:', displaySource, 'BRANCH text_resume',
        ].join('\n'));
        code[inlineSite] = patch[inlineSite];
        code.push(...patch.slice(code.length));
    }
    const callee = install(31, [2,...code], [services.gt]);
    // Explicit localization in disposable RAM only, never a saved artifact.
    if (reenter) sim.memory[services.clistBase + 1] = callee.gt;
    const caller = compile(30, 'LOAD CR1, CR6, #1\nCALL CR1, #0\nHALT', [callee.gt]);
    activate(caller); sim.pc = 1; sim.fault = Sim.prototype.fault;
    for (let reg = 11; reg <= 15; reg++) sim.dr[reg] = 0x12340000 + reg;
    const sentinels = Array.from(sim.dr.slice(11)), heapGT = sim.cr[5].word0;
    let steps = 0, returns = 0, removed = 0, returnValues = null; const calls = [], driverEntries = [];
    while (!sim.halted && steps++ < 20000) {
        if (sim.cr[14].word1 === callee.base) {
            if (sim.pc === 1) driverEntries.push([]);
            driverEntries.at(-1)?.push(sim.memory[callee.base + 1 + sim.pc] >>> 0);
        }
        if ((sim.memory[sim.cr[14].word1 + 1 + sim.pc] >>> 27) === 2)
            calls.push(Array.from(sim.dr.slice(2,6)));
        const opcode = sim.memory[sim.cr[14].word1 + 1 + sim.pc] >>> 27;
        if (opcode === 3 && sim.cr[14].word1 === callee.base)
            returnValues = Array.from(sim.dr.slice(2,9));
        if (opcode === 3 && removeShadow) {
            const index = sim.callStack.findIndex(f =>
                !f.sentinel && f.sz === 1 && f.frameAddress === sim.sto + 2);
            assert(index >= 0, 'remove only the matching diagnostic shadow');
            sim.callStack.splice(index, 1);
            removed++;
        }
        const step = sim.step();
        if (step?.instr?.opcode === 3) returns++;
    }
    assert(sim.halted, 'finite test watchdog');
    assert.deepEqual(Array.from(sim.dr.slice(11)), sentinels, 'no DR11..15 scratch, including on fault');
    assert.equal(sim.cr[5].word0, heapGT, 'caller CR5 authority unchanged');
    return {sim, fields: Array.from(sim.memory.slice(base,base+4)), calls, returns, returnValues,
        removed, driverEntries, code, active:sim.memory[base + offsets.get('pvstate.active')]};
}
test('native literal writes, collective swap and read return', () => {
    const {sim, fields} = privateRun('Set(a,125.5) Set(b,3) Set({a:b,b:a}) return Get(b)');
    assert.equal(sim.dr[1], 0);
    assert.deepEqual(fields, [...Pocket.literal('3'), ...Pocket.literal('125.5')]);
    assert.deepEqual(Array.from(sim.dr.slice(2,4)), Pocket.literal('125.5'));
});
test('compact immediate construction returns exact checked Decimal10 boundaries', () => {
    for (const input of ['0','-9.999999999e99','1e-99','1234567890']) {
        const {sim} = privateRun(`return ${input}`);
        assert.equal(sim.faultLog.length, 0);
        assert.deepEqual(Array.from(sim.dr.slice(2,4)), Pocket.literal(input));
    }
});
test('nested call liveness survives scratch clobbering fixtures', () => {
    const {sim} = privateRun('Set(a,125.5) return Add(a, Negate(b))');
    assert.equal(sim.dr[1], 0);
    assert.deepEqual(Array.from(sim.dr.slice(2,4)), Pocket.literal('125.5'));
});
test('caller heap preserves named values, earlier results and both nested operands without shadows', () => {
    for (const removeShadow of [false,true]) {
        for (const [body, expected, fields, count] of [
            ['Set(a,37) return Add(2,3)', '5', ['37','0'], 1],
            ['Set(a,Add(2,3)) Set(b,Add(7,11)) return a', '5', ['5','18'], 2],
            ['Set(a,37) Set(b,Add(Add(2,3),Add(7,11))) return b', '23', ['37','23'], 3],
        ]) {
            const out = privateRun(body, {removeShadow, addCases:true});
            assert.equal(out.sim.faultLog.length, 0);
            assert.deepEqual(Array.from(out.sim.dr.slice(2,4)), Pocket.literal(expected));
            assert.deepEqual(out.fields, fields.flatMap(Pocket.literal));
            assert.equal(out.calls.length, count + 1, 'driver plus vector service calls');
            assert.equal(out.removed, removeShadow ? count + 1 : 0);
            assert.equal(out.active, 0, 'successful epilogue releases workspace');
        }
    }
});
test('actual service callback rejects active workspace re-entry before modifying named values', () => {
    const out = privateRun('Set(a,37) return Add(2,3)', {reenter:true, removeShadow:true});
    assert.equal(out.calls.length, 3, 'caller -> driver -> service -> same driver');
    assert.equal(out.driverEntries.length, 2, 'callback actually entered the same driver');
    assert.deepEqual(out.driverEntries[1], [...out.code.slice(0,3), 0xf7000000],
        're-entry executes only the active test and rejection, not the method body');
    assert.equal(out.sim.faultLog.at(-1)?.type, 'INVALID_OP');
    assert.equal(out.returns, 0, 're-entry cannot reach an outward return');
    assert.equal(out.active, 1, 'fault does not falsely release the original invocation');
    assert.deepEqual(out.fields, [...Pocket.literal('37'),...Pocket.literal('0')]);
});
test('workspace overflow and incompatible validator clobbers reject lowering', () => {
    const fields = Array.from({length:17}, (_,i) => `n${i}: Decimal10 = 0;`).join(' ');
    const assignments = Array.from({length:17}, (_,i) => `n${i}:1`).join(',');
    assert.throws(() => Pocket.lower(source(`Set({${assignments}}) return n0`)
        .replace('a: Decimal10 = 0; b: Decimal10 = 0;', fields), Native), /temporaries exceed/);
    assert.throws(() => Pocket.lower(source('return a'), {
        emitR1Validation: options => ({...Native.emitR1Validation(options), clobbers:[2,3]}),
    }), /overlaps Decimal10 result/);
});
test('ordinary and unexpected statuses abort collective assignment unchanged', () => {
    for (const failure of [3,4,5,29]) {
        const {sim, fields, calls, active} = privateRun(
            'Set(a,9) Set({a:1,b:Negate(a)}) return Add(a,b)', {failure,removeShadow:true});
        assert.equal(sim.dr[1], failure);
        assert.deepEqual(fields, [...Pocket.literal('9'),...Pocket.literal('0')]);
        assert.equal(calls.length, 2, 'error prevents later Add evaluation');
        assert.equal(active, 0, 'ordinary error releases workspace without replacing status');
    }
});
test('first failed entry or operand prevents later calls and leaves prior Sets intact', () => {
    for (const body of [
        'Set(a,37) Set({a:Negate(a),b:Add(2,3)}) return b',
        'Set(a,37) return Add(Negate(a),Add(2,3))',
    ]) {
        const out = privateRun(body, {failure:29,removeShadow:true,addCases:true});
        assert.equal(out.sim.faultLog.length, 0);
        assert.equal(out.sim.dr[1], 29);
        assert.equal(out.calls.length, 2, 'driver and failing Negate only');
        assert.equal(out.active, 0);
        assert.deepEqual(out.fields, [...Pocket.literal('37'),...Pocket.literal('0')]);
    }
});
test('detected corruption executes native fault without successful return', () => {
    const {sim} = privateRun('return a', {corrupt:true});
    assert.equal(sim.faultLog.at(-1).type, 'INVALID_OP');
    assert.equal(sim.faultLog.at(-1).faultRawWord, 0xf7000000);
});
function textResult(value, length = value.length) {
    return {words:[0,7,14].flatMap(i => Codec.encodeString(value.slice(i,i+7))), length};
}
test('isolated inline native Text framing accepts every length before RETURN', () => {
    for (let length = 1; length <= 16; length++) {
        const text = textResult('A'.repeat(length));
        const {sim, returns, returnValues} = privateRun('return Display(a)', {text, inlineText:true});
        assert.equal(sim.faultLog.length, 0, `Text length ${length}`);
        assert.equal(sim.dr[1], 0);
        assert.equal(returns, 1);
        assert.deepEqual(returnValues, [...text.words, text.length]);
    }
});
test('staged Text and unrelated named values coexist before outward RETURN', () => {
    const text = textResult('ABCDEFGHIJKLMNOP');
    const out = privateRun('Set(a,37) Set(b,Add(2,3)) return Display(a)',
        {text,inlineText:true,addCases:true});
    assert.equal(out.sim.faultLog.length, 0);
    assert.deepEqual(out.returnValues, [...text.words,text.length]);
    assert.deepEqual(out.fields, [...Pocket.literal('37'),...Pocket.literal('5')]);
    assert.equal(out.active, 0);
    // Deliberately NOT a Text transport pass: only the pre-RETURN output
    // is checked, and inline Display is not a real service CALL.
});
test('isolated inline native Text framing faults on malformed outputs before RETURN', () => {
    const badCheck = textResult('ABCDE'); badCheck.words[1] ^= 1;
    const badSecondCheck = textResult('ABCDEFGHI'); badSecondCheck.words[3] ^= 1;
    const badThirdCheck = textResult('ABCDEFGHIJKLMNOP'); badThirdCheck.words[5] ^= 1;
    const wrongType = textResult('ABCDE'); wrongType.words.splice(2,2,...Codec.encode(2,0n));
    for (const text of [badCheck,badSecondCheck,badThirdCheck,wrongType,
        textResult('',0),textResult('ABCDE',17),textResult('ABCDE',0xffffffff),
        textResult('ABCDE',4),textResult('ABCDE',6),
        textResult('ABCDEFGX',5),textResult('ABCDEFGHIJKLMNX',14),
        textResult('ABCDEFGHIJKLMNOPQ',16)]) {
        const {sim, returns} = privateRun('return Display(a)', {text, inlineText:true});
        assert.equal(sim.faultLog.at(-1)?.type, 'INVALID_OP');
        assert.equal(returns, 0, 'rejected driver cannot return');
    }
});
test('real Display CALL and outward RETURN transport all seven Text words', () => {
    const {sim, returns, returnValues} = privateRun('return Display(a)', {text:textResult('ABCDE')});
    assert.equal(sim.faultLog.length, 0);
    assert.equal(returns, 2, 'Display and driver both returned');
    assert.deepEqual(returnValues, [...textResult('ABCDE').words,5]);
    assert.deepEqual(Array.from(sim.dr.slice(2,9)), returnValues);
});
test('browser modules load in served order and expose the same diagnostics', () => {
    const context = vm.createContext({console});
    for (const file of ['r1_native.js','pocket-values.js'])
        vm.runInContext(fs.readFileSync('simulator/' + file,'utf8'), context);
    assert.equal(context.PocketValues.literal('125.5').join(','), Pocket.literal('125.5').join(','));
    const html = fs.readFileSync('simulator/index.html','utf8');
    assert(html.indexOf('src="r1_native.js?') < html.indexOf('src="pocket-values.js?'));
    assert(html.indexOf('src="pocket-values.js?') < html.indexOf('src="cloomc_compiler.js?'));
    assert(context.PocketValues.lower(source('return a'),context.R1Native).source.includes('HARDFAULT R1_CHECK'));
    // Verify read-only IDE summary helpers decode named values, Text, and ordinary errors.
    const ok = context.PocketValues.summarizeRun(
        ['total', 'deliveryCredit'],
        [0x31000238, 0x65000000, 0x29100110, 0x00000000],
        [0, 0, 0x9d333836, 0x2e350000, 0x82000000, 0, 0x82000000, 0, 5],
        {resultType: 'Text'}
    );
    assert.equal(ok.ok, true);
    assert.equal(ok.statusLabel, 'Success');
    assert.equal(ok.returnedText.text, '386.5');
    assert.equal(ok.namedValues[0].text, '386.5');
    assert.equal(ok.namedValues[1].text, '-10');
    const div0 = context.PocketValues.summarizeRun(
        ['total'], [0x31000238, 0x65000000], [0, 3, 0, 0, 0, 0, 0, 0, 0], {resultType: 'Text'}
    );
    assert.equal(div0.ok, false);
    assert.equal(div0.statusLabel, 'Division by zero');
    assert.equal(div0.returnedText, null);
});
console.log(`${checks} checks passed. Driver fits 512 words. Native fixture Text transport passes; service packaging and FPGA remain separate.`);
