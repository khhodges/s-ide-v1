'use strict';
const assert = require('node:assert/strict');
const Compiler = require('./cloomc_compiler');
const Builder = require('./lump_builder');
const Codec = require('./lump-api-codec');
const Contract = require('./lump-api-contract');
const fs = require('node:fs');
// Exercise the separately reviewed root-Amoeba dialect. The ordinary IDE
// example now uses the source-owned portable/local-instance contract.
const source = fs.readFileSync(__dirname + '/cloomc/threads_run_next.cloomc', 'utf8')
    .replace(/(DREAD DR3|DWRITE DR4), Turn\b/g, '$1, thread.self.Turn');
const layout = {thread:'Thread.1', instance:'threads', heapWords:32,
    reservations:[{name:'Turn',type:'U32',offset:7,words:1,initial:1}]};
const compile = (text = source, options = {}) => new Compiler().compile(text, [], options);
let count = 0;
function test(name, fn) { fn(); count++; console.log('PASS ' + name); }
function good(result) { assert.deepEqual(result.errors, []); return result; }
function bad(text, options, message) {
    const result = compile(text, options);
    assert(result.errors.some(e => message.test(e.message)), JSON.stringify(result.errors));
}
test('portable declarations compile without inventing an offset or initializing memory', () => {
    const result = good(compile());
    assert.equal(result.tupleContract.status, 'unresolved');
    assert.deepEqual(result.tupleContract.declarations,
        [{name:'Turn',type:'U32',initial:1,words:1}]);
    assert.equal(result.tupleContract.accesses.length, 2);
    assert(result.warnings.some(w => w.code === 'TUPLE_BINDING_DEFERRED'));
    // Two unresolved accesses and the existing malformed-Turn HardFault.
    assert.equal(result.methods[0].code.filter(w => (w >>> 0) === 0xf7000000).length, 3);
});
test('explicit nonzero binding emits exactly the old native instructions', () => {
    const result = good(compile(source, {tupleLayout:layout}));
    const numeric = source.replace(/tuples\s*\{[^}]*\}/, '')
        .replace('DREAD DR3, thread.self.Turn', 'DREAD DR3, CR5, #7')
        .replace('DWRITE DR4, thread.self.Turn', 'DWRITE DR4, CR5, #7');
    assert.deepEqual(result.methods[0].code, good(compile(numeric)).methods[0].code);
    assert.equal(result.tupleContract.status, 'bound');
    assert.equal(layout.reservations[0].offset, 7);
});
test('embedded compact and expanded APIs retain the exact tuple contract', () => {
    for (const options of [{}, {tupleLayout:layout}]) {
        const result = good(compile(source, options)), lump = Builder.buildLump(result);
        const api = Builder.buildApiDefinition(result, lump.words);
        const header = {cw:lump.cw, cc:lump.cc};
        const stored = JSON.parse(Contract.serialize(Codec.encode(api, header), header));
        assert.deepEqual(stored.tuple_contract, result.tupleContract);
        assert.deepEqual(Codec.expand(stored, lump.words).tuple_contract, result.tupleContract);
    }
});
test('tuple compiler context does not leak into a later portable compile', () => {
    const compiler = new Compiler();
    good(compiler.compile(source, [], {tupleLayout:layout}));
    assert.equal(good(compiler.compile(source, [])).tupleContract.status, 'unresolved');
});
test('unknown, duplicate and unsupported declarations fail explicitly', () => {
    bad(source.replace('DR3, thread.self.Turn','DR3, thread.self.Missing'), {}, /Unknown tuple Missing/);
    bad(source.replace('Turn: U32 = 1;', 'Turn: U32 = 1; turn: U32 = 0;'), {}, /Duplicate tuple/);
    bad(source.replace('U32 = 1', 'GT = 1'), {}, /Expected scalar tuple/);
    bad(source.replace('Turn: U32 = 1;', 'Turn: U32 = 1'), {}, /Expected scalar tuple/);
    bad(source.replace('U32 = 1', 'U32 = -1'), {}, /out-of-range/);
    bad(source.replace('U32 = 1', 'U32 = 4294967296'), {}, /out-of-range/);
});
test('I32 lower bound and U32 upper bound are preserved exactly', () => {
    for (const declaration of ['I32 = -2147483648', 'U32 = 4294967295'])
        good(compile(source.replace('U32 = 1', declaration)));
    bad(source.replace('U32 = 1', 'I32 = -2147483649'), {}, /out-of-range/);
});
test('binding rejects missing, stale, overlapping and out-of-bounds reservations', () => {
    for (const patch of [{offset:-1},{offset:1024},{offset:32},{words:2},{type:'I32'},{initial:0}]) {
        const changed = {...layout, reservations:[{...layout.reservations[0], ...patch}]};
        bad(source, {tupleLayout:changed}, /reservation/);
    }
    bad(source, {tupleLayout:{...layout, instance:''}}, /explicit Thread/);
    bad(source, {tupleLayout:{...layout, reservations:[]}}, /matching U32/);
    bad(source, {tupleLayout:{...layout, reservations:[
        ...layout.reservations, {name:'Other',type:'U32',initial:0,offset:7,words:1}
    ]}}, /overlapping/);
});
test('stored tuple metadata is validated rather than silently discarded', () => {
    const result = good(compile()), lump = Builder.buildLump(result);
    const api = Codec.encode(Builder.buildApiDefinition(result,lump.words), {cw:lump.cw,cc:lump.cc});
    api.tuple_contract.declarations[0].type = 'GT';
    assert.throws(() => Contract.serialize(api,{cw:lump.cw,cc:lump.cc}), /tuple declaration/);
});
console.log(`${count} named tuple compiler checks passed`);
