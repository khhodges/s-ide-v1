'use strict';
// Compile/portable-frame/bind regression for the owner's future threads API.
// Targets below are isolated binding fixtures, not an implemented scheduler.
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const Compiler = require('./cloomc_compiler');
const Builder = require('./lump_builder');
const Guard = require('./symbolic-lump-guard');
const sourceFor = instruction => `abstraction ide.ForwardCaller {
capabilities { SELF E, ide.threads E }
method Start() {
${instruction}
RETURN
}
}`;
const authority = methods => ({callApiAuthorities: {
    'ide.threads': {embedded:true, api:{methods}},
}});
for (const instruction of [
    'CALL ide.threads.runNext',
    'CALL ide.threads, runNext',
    'CALL CR6[ide.threads], runNext',
    'CALLEQ ide.threads.runNext',
]) {
    const result = new Compiler().compile(sourceFor(instruction), []);
    assert.deepEqual(result.errors, [], instruction);
    assert(result.warnings.some(w => w.code === 'CALL_BINDING_DEFERRED' && w.line === 4));
    const lump = Builder.buildLump(result);
    const api = Builder.buildApiDefinition(result, lump.words);
    const words = Builder.embedSelfDefinition(lump.words, api, sourceFor(instruction), 2, 'cloomc');
    const contract = Guard.validate(words).contract;
    assert.equal(contract.calls.length, 1);
    const call = contract.calls[0];
    assert.equal(call.full_name, 'ide.threads.runNext');
    assert.equal(call.row, 1);
    assert.equal(call.condition, instruction.startsWith('CALLEQ') ? 0 : 14);
    assert.equal(words[call.word_offset] >>> 0, Guard.placeholder(call.condition));
    assert.equal(words.at(-1), 0, 'future target has no fabricated authority');

    // Bind the exact embedded bytes, not client-supplied relocation metadata.
    const bound = spawnSync('python3', ['-c', `
import json, sys
from server.symbolic_binding import embedded, bind
w = json.load(sys.stdin)
c = embedded(w)
owner = dict(name="ide.ForwardCaller", slot=16, seq=1, rights=["E"])
target = dict(name="ide.threads", slot=19, seq=3, rights=["E"],
              methods=[dict(name="runNext", index=5)])
cases = {}
for name, targets in (
    ("valid", [target]), ("missing", []),
    ("wrong_method", [dict(target, methods=[dict(name="other", index=5)])]),
    ("private", [dict(target, methods=[dict(name="runNext", index=5, visibility="private")])]),
    ("no_rights", [dict(target, rights=[])]),
    ("ambiguous", [target, dict(target, slot=20)])):
    local, report = bind(w, c, owner, targets)
    cases[name] = dict(word=local[c["calls"][0]["word_offset"]],
                       status=report["calls"][0]["status"])
assert embedded(w) == c
json.dump(cases, sys.stdout)
`], {input:JSON.stringify(words), encoding:'utf8', cwd:require('node:path').join(__dirname, '..')});
    assert.equal(bound.status, 0, bound.stderr);
    const cases = JSON.parse(bound.stdout);
    assert.equal(cases.valid.status, 'bound');
    assert.equal(cases.valid.word >>> 0,
        ((2 << 27) | (call.condition << 23) | (8 << 15) | (6 << 5) | 1) >>> 0);
    for (const [name, outcome] of Object.entries(cases)) {
        if (name === 'valid') continue;
        assert.equal(outcome.status, 'unresolved', name);
        assert.equal(outcome.word >>> 0, Guard.placeholder(call.condition), name);
    }
}
const known = new Compiler().compile(sourceFor('CALL ide.threads.runNext'), [],
    authority([{name:'runNext', index:5}]));
assert.deepEqual(known.errors, []);
assert(!known.methods[0].symbolicCalls?.length);
assert(known.methods[0].code.includes(0x170400c1), 'known method emits real indexed CALL');
for (const methods of [[], [{name:'other', index:0}], [{name:'runNext', index:0, visibility:'private'}]]) {
    const invalid = new Compiler().compile(sourceFor('CALL ide.threads.runNext'), [], authority(methods));
    assert(invalid.errors.length, 'known missing/private method must not become a forward reference');
}
for (const instruction of [
    'CALL ide.typo.runNext', 'CALL ide.threads', 'CALL ide.threads.runNext()',
    'CALL CR6[ide.threads.runNext()]',
]) {
    assert(new Compiler().compile(sourceFor(instruction), []).errors.length, instruction);
}
console.log('PASS forward named calls: browser compile, canonical portable bytes,');
console.log('     conditional binding, exact method selectors and rejected invalid targets/syntax.');
