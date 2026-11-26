'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {fixture, compile} = require('./threads_run_next_fixture');
let checks = 0;
function test(name, fn) { fn(); checks++; console.log('PASS', name); }
test('fresh root Amoeba initializes Turn with native DWRITE before the first CHANGE', () => {
    const f = fixture([{controller:50, workers:[51,52], nativeRoot:true, turnOffset:7}]);
    const i = f.instances[0];
    assert.equal(f.sim.memory[i.turnAddress], 0, 'no host-seeded Turn');
    assert.equal(i.caller.compiled.result.abstractionName, 'ide.Amoeba');
    assert.equal(i.caller.compiled.source,
        fs.readFileSync(__dirname + '/cloomc/amoeba_thread_root.cloomc', 'utf8'),
        'execute the actual authored root, not a translated fixture');
    assert(f.run(() => f.handoffs.length === 1));
    assert.equal(f.handoffs[0].to, 51, 'initial Turn selects the first worker');
    assert.equal(f.sim.memory[i.turnAddress], 2, 'successor published before CHANGE');
    assert.deepEqual(f.sim.faultLog, []);
});
test('saved root continuation resumes without repeating setup across many turns', () => {
    const f = fixture([{controller:50, workers:[51,52], nativeRoot:true}]);
    const i = f.instances[0];
    let rootWrites = 0;
    const original = f.sim.step.bind(f.sim);
    f.sim.step = function () {
        const raw = this.memory[this.cr[14].word1 + 1 + this.pc] >>> 0;
        if (this._currentThreadSlot === 50 && this.cr[14].word1 === i.caller.base &&
                raw >>> 27 === 17) rootWrites++;
        return original();
    };
    assert(f.run(() => f.handoffs.length >= 24));
    assert.deepEqual(f.handoffs.filter(h => h.from === 50).map(h => h.to),
        Array.from({length:12}, (_,n) => n % 2 ? 52 : 51));
    assert.equal(rootWrites, 1, 'native root setup executes exactly once');
    assert.equal(f.sim.memory[i.controller.base + f.layout.heapStart + 1], 5000,
        'unrelated heap words are unchanged');
    const value = f.sim.memory[i.turnAddress];
    compile(i.service.compiled.source, {tupleLayout:i.config.tupleLayout});
    assert.equal(f.sim.memory[i.turnAddress], value, 'compilation does not reset a running instance');
    assert.deepEqual(f.sim.faultLog, []);
});
test('root does not RETURN when an empty worker list reports success', () => {
    const f = fixture([{controller:50, workers:[], nativeRoot:true}]);
    assert.equal(f.run(() => false, 250), false);
    assert.equal(f.sim.memory[f.instances[0].turnAddress], 0);
    assert.equal(f.sim.halted, false);
    assert.equal(f.handoffs.length, 0);
    assert.deepEqual(f.sim.faultLog, []);
});
test('setup without heap write authority faults before any worker runs', () => {
    const f = fixture([{controller:50, workers:[51], nativeRoot:true}]);
    f.sim.cr[5].word0 = f.gt(50, 'R');
    f.run(() => f.sim.faultLog.length > 0);
    assert.equal(f.handoffs.length, 0);
    assert.equal(f.sim.memory[f.instances[0].turnAddress], 0);
    assert.equal(f.sim.faultLog[0].type, 'PERMISSION');
});
test('same Thread-scoped name on separate fresh contexts has independent storage', () => {
    const first = fixture([{controller:50, workers:[51,52], nativeRoot:true}]);
    const second = fixture([{controller:60, workers:[61,62], nativeRoot:true}]);
    assert(first.run(() => first.handoffs.length === 1));
    assert.equal(first.sim.memory[first.instances[0].turnAddress], 2);
    assert.equal(second.sim.memory[second.instances[0].turnAddress], 0);
    assert(second.run(() => second.handoffs.length === 1));
    assert.equal(second.sim.memory[second.instances[0].turnAddress], 2);
    assert(first.run(() => first.handoffs.length === 3));
    assert.equal(first.sim.memory[first.instances[0].turnAddress], 1);
    assert.equal(second.sim.memory[second.instances[0].turnAddress], 2);
});
test('root setup materializes declared U32 and I32 initial values, not duplicate literals', () => {
    const template = fs.readFileSync(__dirname + '/cloomc/amoeba_thread_root.cloomc', 'utf8');
    for (const [type, initial] of [['U32',0x12345678],['U32',0xffffffff],['I32',-2147483648]]) {
        const source = template.replace('Turn: U32 = 1;', `Turn: U32 = 1;\n        Probe: ${type} = ${initial};`);
        const f = fixture([{controller:50,workers:[51],nativeRoot:true,rootSource:source,
            rootTupleLayout:{thread:'fixture.controller',instance:'thread.self',heapWords:418,
                reservations:[
                    {name:'Turn',type:'U32',offset:0,words:1,initial:1},
                    {name:'Probe',type,offset:7,words:1,initial}
                ]}}]);
        const address = f.instances[0].controller.base + f.layout.heapStart + 7;
        assert.equal(f.sim.memory[address], 0);
        assert(f.run(() => f.handoffs.length === 1));
        assert.equal(f.sim.memory[address] >>> 0, initial >>> 0);
        assert.deepEqual(f.sim.faultLog, []);
    }
});
test('initialization cannot be placed in a repeated method or after application work', () => {
    const template = fs.readFileSync(__dirname + '/cloomc/amoeba_thread_root.cloomc', 'utf8');
    const Compiler = require('./cloomc_compiler');
    for (const source of [
        template.replace('main method Start()', 'method Start()'),
        template.replace('initialize thread.self;', 'IADD DR3, DR0, #1\ninitialize thread.self;'),
        template.replace('initialize thread.self;', 'initialize thread.self;\ninitialize thread.self;'),
        template.replace('ide.Amoeba {', 'ide.OtherRoot {')
    ]) {
        const result = new Compiler().compile(source, []);
        assert(result.errors.some(e => /once, first in the root/.test(e.message)));
    }
});
console.log(`${checks} native Amoeba Thread-tuple checks passed`);
