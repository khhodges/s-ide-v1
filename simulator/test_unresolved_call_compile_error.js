'use strict';
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const Assembler = require('./assembler');
global.ChurchAssembler = Assembler;
const Compiler = require('./cloomc_compiler');
for (const instruction of ['CALL test.Target', 'CALLEQ test.Target.Run', 'CALL test.Target, Run',
        'CALL CR6[test.Target], Run']) {
    const deferred = instruction !== 'CALL test.Target';
    const asm = new Assembler();
    asm.setLocalClistSlots({'test.Target': 1});
    const result = asm.assemble(instruction);
    assert.equal(result.errors.length === 0, deferred, JSON.stringify(result.errors));
    assert.equal((result.symbolicCalls || []).length, deferred ? 1 : 0);
    const source = `abstraction test.Caller {
capabilities {
SELF E
test.Target E
}
method Start {
${instruction}
RETURN
}
}`;
    const browserResult = new Compiler().compile(source, []);
    assert.equal(browserResult.errors.length === 0, deferred, JSON.stringify(browserResult.errors));
    if (deferred) assert(browserResult.warnings.some(w =>
        w.line === 7 && w.code === 'CALL_BINDING_DEFERRED'));
    const worker = spawnSync(process.execPath, ['server/compile_worker.js'], {
        input: JSON.stringify({source, language:'assembly', tier:2}), encoding:'utf8'
    });
    assert.equal(worker.status, 0, worker.stderr);
    const response = JSON.parse(worker.stdout);
    assert.equal(response.ok, deferred, worker.stdout);
    if (deferred) {
        assert(response.words, 'portable compilation returns candidate words');
        assert(response.warnings.some(w => /unresolved until binding/.test(w.message)));
    } else {
        assert.match(worker.stdout, /Cannot encode CALL.*unresolved/);
        assert(!response.words, 'a call without a method remains invalid');
    }
}
const nativeSource = 'abstraction test.Native {\ncapabilities {\nSELF E\ntest.Target E\n}\nmethod Run() {\nCALL test.Target.Run\n}\n}';
const native = spawnSync(process.execPath, ['server/compile_worker.js'], {
    input: JSON.stringify({source:nativeSource, language:'javascript'}), encoding:'utf8'
});
const nativeResult = JSON.parse(native.stdout);
assert.equal(nativeResult.ok, true, native.stdout);
assert(nativeResult.warnings.some(w => /unresolved until binding/.test(w.message)));
const explicit = new Assembler().assemble('CALL CR1, #1');
assert.equal(explicit.errors.length, 0, JSON.stringify(explicit.errors));
assert.equal(explicit.words[0] >>> 27, 2);
const exactUserSource = require('node:fs').readFileSync(
    require('node:path').join(__dirname, '../tests/fixtures/amoeba-named-call.cloomc'), 'utf8');
assert.match(exactUserSource.split('\n')[24], /^\s*;/);
assert.match(exactUserSource.split('\n')[25], /^\s*CALL ide.CapabilityTest, Run$/);
const userDeferred = new Compiler().compile(exactUserSource, []);
assert.deepEqual(userDeferred.errors, []);
assert(userDeferred.warnings.some(w => w.line === 26 && w.code === 'CALL_BINDING_DEFERRED'));
const userCompiled = new Compiler().compile(exactUserSource, [], {callApiAuthorities: {
    'ide.CapabilityTest': {embedded:true, api:{methods:[{name:'Run',index:0}]}}
}});
assert.deepEqual(userCompiled.errors, []);
assert(userCompiled.methods[0].code.includes(0x17040021));
for (const syntax of ['CALL test.Target, Run', 'CALL test.Target.Run', 'CALLEQ test.Target, Run']) {
    const asm = new Assembler({'test.Target': {Run: {index:0}}});
    asm.setLocalClistSlots({'test.Target':1});
    const r = asm.assemble(syntax);
    assert.deepEqual(r.errors, []);
    assert.equal(r.words[0] >>> 27, 2);
    assert.equal((r.words[0] >>> 15) & 15, 8);
    assert.equal(r.words[0] & 31, 1);
    assert.equal((r.words[0] >>> 5) & 127, 1);
}
// Preserve physical source coordinates with comments before and after CALL.
const numberedSource = Array(6).fill('; comment').join('\n') +
    '\nabstraction test.Numbered {\ncapabilities {\nSELF E,\ntest.Target E,\ntest.Other E,\nThread.2\n}\nmethod Start {\n' +
    Array(10).fill('; comment').join('\n') +
    '\nCALL test.Target, Run\n; comment on line 26\nRETURN\n}\n}';
assert.equal(numberedSource.split('\n')[24], 'CALL test.Target, Run');
const unknown = new Compiler().compile(numberedSource, []);
assert.deepEqual(unknown.errors, []);
assert(unknown.warnings.some(w => w.line === 25 && w.code === 'CALL_BINDING_DEFERRED'));
const authority = {'test.Target': {embedded:true, api:{methods:[{name:'Run',index:0}]}}};
const known = new Compiler().compile(numberedSource, [], {callApiAuthorities:authority});
assert.deepEqual(known.errors, []);
assert(known.methods[0].code.some(w => w === 0x17040021));
const resolvedWorker = spawnSync(process.execPath, ['server/compile_worker.js'], {
    input:JSON.stringify({source:numberedSource,language:'assembly',
        _resolved_call_api_authorities:authority}), encoding:'utf8'
});
assert.equal(JSON.parse(resolvedWorker.stdout).ok, true, resolvedWorker.stdout);
assert.match(require('node:fs').readFileSync(require('node:path').join(__dirname,
    'app-compile.js'), 'utf8'), /No method conventions\|Cannot encode CALL\.\*unresolved/,
    'missing browser API must reach server resolution rather than fail early');
console.log('PASS explicit named methods defer through browser/server; bare calls fail and known methods encode');
