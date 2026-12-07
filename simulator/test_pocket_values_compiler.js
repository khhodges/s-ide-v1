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
test('source diagnostics reject duplicates, undeclared names and incompatible types', () => {
    for (const [body, error] of [
        ['Set({a:1,a:2}) return a', /Duplicate Set/],
        ['Set(missing,1) return a', /Unknown declared/],
        ['Set(a,Display(b)) return a', /requires Decimal10/],
        ['return Display(a)', /must produce Decimal10/],
        ['return Add(a)', /Expected ,/],
        ['return Unsupported(a)', /Unsupported Pocket/],
    ]) assert.throws(() => Pocket.parse(source(body)), error);
});
test('compacted example fits while oversized drivers and missing identities still fail', () => {
    const example = fs.readFileSync('simulator/cloomc/pocket_v1_named_values.cloomc','utf8');
    const result = new Compiler().compile(example, []);
    assert.equal(result.pocketContract.executableWords, 426);
    assert(result.pocketContract.executableWords <= 512);
    assert.equal(result.pocketContract.headerWords, 1);
    assert(!result.errors.some(e => e.code === 'POCKET_REVIEW_CEILING'));
    assert(result.errors.some(e => /canonical dot-name/.test(e.message)));
    const oversized = new Compiler().compile(example.replace('Set(price, 125.50)',
        Array(25).fill('Set(price, 125.50)').join('\n')), []);
    assert(oversized.errors.some(e => e.code === 'POCKET_REVIEW_CEILING'));
    assert.deepEqual(oversized.methods, [], 'oversize driver is not an executable candidate');
    // A public compile of even a small program still requires real identity.
    assert(new Compiler().compile(source('return a'),[]).errors.some(e => /canonical dot-name/.test(e.message)));
});
function privateRun(body, {failure = 0, corrupt = false, text = null, inlineText = false} = {}) {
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
    const services = install(32, assembleLump([stub(0),stub(0),stub(0),stub(0),negate,display]).buf.slice(1));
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
        // Real RETURN cannot carry the reviewed DR4..8 Text output today.
        const patch = asm([
            ...Array(inlineSite).fill('NOP'), 'BRANCH text_fixture',
            'text_resume:', ...Array(code.length - inlineSite - 1).fill('NOP'),
            'text_fixture:', displaySource, 'BRANCH text_resume',
        ].join('\n'));
        code[inlineSite] = patch[inlineSite];
        code.push(...patch.slice(code.length));
    }
    const callee = install(31, [2,...code], [services.gt]);
    const caller = compile(30, 'LOAD CR1, CR6, #1\nCALL CR1, #0\nHALT', [callee.gt]);
    activate(caller); sim.pc = 1; sim.fault = Sim.prototype.fault;
    for (let reg = 11; reg <= 15; reg++) sim.dr[reg] = 0x12340000 + reg;
    const sentinels = Array.from(sim.dr.slice(11)), heapGT = sim.cr[5].word0;
    let steps = 0, returns = 0, returnValues = null; const calls = [];
    while (!sim.halted && steps++ < 20000) {
        if ((sim.memory[sim.cr[14].word1 + 1 + sim.pc] >>> 27) === 2)
            calls.push(Array.from(sim.dr.slice(2,6)));
        const opcode = sim.memory[sim.cr[14].word1 + 1 + sim.pc] >>> 27;
        if (opcode === 3 && sim.cr[14].word1 === callee.base)
            returnValues = Array.from(sim.dr.slice(2,9));
        const step = sim.step();
        if (step?.instr?.opcode === 3) returns++;
    }
    assert(sim.halted, 'finite test watchdog');
    assert.deepEqual(Array.from(sim.dr.slice(11)), sentinels, 'no DR11..15 scratch, including on fault');
    assert.equal(sim.cr[5].word0, heapGT, 'caller CR5 authority unchanged');
    return {sim, fields: Array.from(sim.memory.slice(base,base+4)), calls, returns, returnValues};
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
test('ordinary and unexpected statuses abort collective assignment unchanged', () => {
    for (const failure of [3,4,5,29]) {
        const {sim, fields} = privateRun('Set(a,9) Set({a:1,b:Negate(a)}) return Add(a,b)', {failure});
        assert.equal(sim.dr[1], failure);
        assert.deepEqual(fields, [...Pocket.literal('9'),...Pocket.literal('0')]);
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
test('real Display CALL exposes incompatible Text return ABI rather than claiming success', () => {
    const {sim, returns, returnValues} = privateRun('return Display(a)', {text:textResult('ABCDE')});
    assert.equal(sim.faultLog.at(-1)?.type, 'INVALID_OP');
    assert.equal(returns, 1, 'Display returned but its DR4..8 were restored from the caller');
    assert.equal(returnValues, null, 'no successful driver Text return');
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
});
console.log(`${checks} checks passed. Driver fits 512 words; compiler milestone INCOMPLETE: canonical identity and Text RETURN ABI blockers. Inline Text fixtures are NOT service transport, calculator arithmetic or FPGA qualification.`);
