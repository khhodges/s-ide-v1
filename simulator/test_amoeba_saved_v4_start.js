'use strict';

// Run the exact latest saved Amoeba v4 binary with disposable named-instance
// bindings. This is simulator evidence only, not a Genesis trial or FPGA test.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const {fixture} = require('./amoeba_named_fixture');
const {demonstration} = require('../scripts/build_amoeba_named');
const {compileSource} = require('../scripts/build_amoeba_flag');

const binary = fs.readFileSync(
    __dirname + '/../server/lumps/ide.Amoeba.1.513f38bc.lump');
assert.equal(crypto.createHash('sha256').update(binary).digest('hex'),
    '050b9dd26700c7a96691aee3411260c60bd6e191c3456eac1b2a0e396a409f0d',
    'latest saved Amoeba v4 bytes changed');
const words = Array.from({length:binary.length / 4},
    (_,i) => binary.readUInt32BE(i * 4));
const supervisor = compileSource(`abstraction test.Supervisor {
 capabilities { SELF E, test.AmoebaThread }
 method Run() {
Again:
 LOAD CR1, CR6, #1
 CHANGE CR1
 BRANCH Again
 }
}`);

for (let thread = 0; thread < 3; thread++) {
    const f = fixture();
    const app = demonstration(f.artifacts.binding);
    const appSlot = 48, supervisorSlot = 49;
    const appBase = 49152, supervisorBase = 57344;

    // Replace only the disposable fixture's generated Amoeba with the exact
    // saved v4 binary; provision its declared peers and stores in fixture RAM.
    f.install(f.slots.amoeba, f.bases.amoeba, words);
    const amoebaCaps = f.bases.amoeba + words.length - 20;
    f.sim.memory.set(f.caps, amoebaCaps);

    f.install(appSlot, appBase, app.words);
    f.sim.memory.set([f.gt(appSlot, 'E'), f.gt(f.slots.queue, 'E')],
        appBase + app.words.length - app.cc);
    f.install(supervisorSlot, supervisorBase, supervisor.words);
    f.sim.memory.set([f.gt(supervisorSlot, 'E'),
        f.gt(f.slots.thread[thread])],
    supervisorBase + supervisor.words.length - supervisor.cc);
    for (const root of f.artifacts.binding.roots)
        f.sim.memory[amoebaCaps + root.entryRow] = f.gt(appSlot, 'E');
    f.sim.memory[amoebaCaps + f.artifacts.binding.supervisorRow] =
        f.gt(f.slots.stranger);

    const root = f.layout.stackEnd - 2, sto = root - 2;
    const base = f.bases.stranger;
    f.sim.memory[base + root + 1] = f.gt(supervisorSlot, 'E');
    f.sim.memory[base + root + 2] =
        f.sim._packFrameWordRaw(0x7fff, 1, f.layout.stackEnd);
    f.sim.memory[base + sto + 1] = f.gt(supervisorSlot, 'E');
    f.sim.memory[base + sto + 2] =
        f.sim._packFrameWordRaw(supervisor.words[1] - 1, 1, root);
    f.sim.memory[base + f.layout.protectedStoOffset] =
        f.sim._packProtectedIndicator(sto, 1, {}, 0);
    f.sim.memory[base + f.layout.capsStart] = f.gt(supervisorSlot, 'E');

    let supervisorYields = 0;
    const result = f.run(thread, 2, {target:'amoeba', cut:(sim,trace) => {
        supervisorYields = trace.filter(item =>
            item.slot === supervisorSlot && (item.raw >>> 27) === 4).length;
        return supervisorYields >= 2;
    }});
    assert.equal(result.fault, null, JSON.stringify(result.fault));
    assert.equal(result.cut, true, 'test harness must stop after two turns');
    assert.equal(supervisorYields, 2);
    assert.equal(f.sim._currentThreadSlot, f.slots.thread[thread]);
    assert(result.trace.some(item => item.slot === appSlot));
    assert(result.trace.some(item => item.slot === supervisorSlot));
    for (const store of f.stores) {
        assert.equal(f.sim.memory[store.base + 6], store.thread === thread ? 2 : 0,
            'two completed dispatcher turns update only the active Thread');
        if (store.thread === thread)
            assert.equal(f.sim.memory[store.base + 7], 100 + store.selector);
    }
}

console.log('PASS exact saved Amoeba v4 Start repeats twice with three disposable Thread bindings.');
