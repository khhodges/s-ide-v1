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
test('review ceiling and canonical dependency prevent example publication', () => {
    const example = fs.readFileSync('simulator/cloomc/pocket_v1_named_values.cloomc','utf8');
    const result = new Compiler().compile(example, []);
    assert.equal(result.pocketContract.executableWords, 835);
    assert.equal(result.pocketContract.headerWords, 1);
    assert(result.errors.some(e => e.code === 'POCKET_REVIEW_CEILING'));
    assert(result.errors.some(e => /canonical dot-name/.test(e.message)));
    assert.deepEqual(result.methods, [], 'oversize driver is not an executable candidate');
    // A public compile of even a small program still requires real identity.
    assert(new Compiler().compile(source('return a'),[]).errors.some(e => /canonical dot-name/.test(e.message)));
});
function privateRun(body, {failure = 0, corrupt = false} = {}) {
    const result = frontend(source(body));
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
    const services = install(32, assembleLump([stub(0),stub(0),stub(0),stub(0),negate,stub(0)]).buf.slice(1));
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
    for (const site of method.tupleAccesses) {
        const words = asm(`${site.operation} DR${site.register}, CR5, #${offsets.get(site.name)}`);
        assert.equal(words.length, 1); code[site.addr] = words[0];
    }
    for (const site of method.symbolicCalls || []) {
        const index = result.pocketContract.methodIndices[site.full_name.split('.')[1]];
        // Compiler-selected symbolic name, resolved ONLY in this fixture.
        assert.equal(site.row, 1);
        const words = asm(`capabilities { SELF E, test.Pocket E }\nCALL CR6[test.Pocket], #${index}`);
        assert.equal(words.length, 1); code[site.addr] = words[0];
        assert.equal((words[0] >>> 5) & 0x7f, index + 1, 'wire selector has exactly one +1');
    }
    const callee = install(31, [2,...code], [services.gt]);
    const caller = compile(30, 'LOAD CR1, CR6, #1\nCALL CR1, #0\nHALT', [callee.gt]);
    activate(caller); sim.pc = 1; sim.fault = Sim.prototype.fault;
    let steps = 0; const calls = [];
    while (!sim.halted && steps++ < 20000) {
        if ((sim.memory[sim.cr[14].word1 + 1 + sim.pc] >>> 27) === 2)
            calls.push(Array.from(sim.dr.slice(2,6)));
        sim.step();
    }
    assert(sim.halted, 'finite test watchdog');
    return {sim, fields: Array.from(sim.memory.slice(base,base+4)), calls};
}
test('native literal writes, collective swap and read return', () => {
    const {sim, fields} = privateRun('Set(a,125.5) Set(b,3) Set({a:b,b:a}) return Get(b)');
    assert.equal(sim.dr[1], 0);
    assert.deepEqual(fields, [...Pocket.literal('3'), ...Pocket.literal('125.5')]);
    assert.deepEqual(Array.from(sim.dr.slice(2,4)), Pocket.literal('125.5'));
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
console.log(`${checks} checks passed. Compiler milestone INCOMPLETE pending size/identity review; fixtures are NOT calculator arithmetic or FPGA qualification.`);
