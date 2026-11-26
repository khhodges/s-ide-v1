'use strict';
// Disposable preinitialization only; run() only steps exact native instructions.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Compiler = require('./cloomc_compiler');
const Builder = require('./lump_builder');
const Simulator = require('./simulator');
const Thread = require('./thread_design');

const source = fs.readFileSync(__dirname + '/cloomc/threads_run_next.cloomc', 'utf8');
function compile(text, options = {}) {
    const result = new Compiler().compile(text, [], options);
    assert.deepEqual(result.errors, [], text);
    const lump = Builder.buildLump(result);
    const api = Builder.buildApiDefinition(result, lump.words);
    const words = Builder.embedSelfDefinition(lump.words, api, text, 2, 'cloomc');
    return {result, lump, api, words, source:text};
}
const candidate = compile(source);
const callerSource = `abstraction ide.TurnCaller {
capabilities { SELF E, ide.threads E }
method Start() {
loop:
    CALL ide.threads.runNext
    IADD DR10, DR10, #1
    BRANCH loop
}
}`;
const workerSource = (mode = 'yield') => `abstraction ide.TurnWorker {
capabilities { SELF E, ide.Controller.Thread, ide.WorkHelper E }
method Start() {
loop:
    CALL CR6[ide.WorkHelper], #0
    IADD DR10, DR10, #1
    IADD DR2, DR0, #${mode === 'never' ? 99 : 7}
    DWRITE DR2, CR5, #0
    ${mode === 'never' ? 'BRANCH loop' : mode === 'return' ? 'RETURNAL #0' :
        'LOAD CR2, CR6, #1\n    CHANGE CR2\n    BRANCH loop'}
}
}`;
const helperSource = `abstraction ide.WorkHelper {
capabilities { SELF E }
method Run() {
    IADD DR1, DR0, #0
    RETURNAL #0
}
}`;

// Each plan gets a controller, private code bindings, state and immutable list.
// Slots are explicit test input, not runtime dispatch constants.
function fixture(plans = [{controller:50, workers:[51,52,53]}]) {
    const sim = new Simulator();
    const gt = (slot, rights = '', seq = 0) => sim.createGT(seq, slot,
        Object.fromEntries([...rights].map(r => [r,1])), 1) >>> 0;
    let nextSlot = 80, nextBase = 0x2000, threadBase = 0x10000;
    const objects = [], instances = [];
    function object(words, {slot = nextSlot++, typ = 'object'} = {}) {
        const base = nextBase;
        nextBase += words.length;
        assert(nextBase < threadBase, 'fixture storage overlap');
        const o = {slot,base,words:[...words],typ};
        objects.push(o);
        return o;
    }
    function program(compiled) {
        const p = object(compiled.words, {typ:'code'});
        Object.assign(p, {compiled, entryPC:compiled.words[1] - 1});
        return p;
    }
    function bind(p, caps) {
        const cc = p.words[0] & 255;
        assert.equal(cc, caps.length + 1);
        p.words.splice(p.words.length - cc, cc, gt(p.slot,'E'), ...caps);
    }
    function thread(slot, entry) {
        const base = threadBase;
        threadBase += 512;
        const t = {slot,base,words:Array(512).fill(0),entry,typ:'thread'};
        objects.push(t);
        return t;
    }
    for (const plan of plans) {
        const service = program(candidate);
        const controllerSource = plan.peer === undefined ? callerSource : callerSource
            .replace('ide.threads E }','ide.threads E, ide.Peer.Thread }')
            .replace('    BRANCH loop','    LOAD CR2, CR6, #2\n    CHANGE CR2\n    BRANCH loop');
        const caller = program(compile(controllerSource, {callApiAuthorities:{
            'ide.threads':{embedded:true,api:candidate.api},
        }}));
        const helper = program(compile(helperSource));
        bind(helper, []);
        const controller = thread(plan.controller, caller);
        const workers = plan.workers.map((slot,i) => {
            const code = program(compile(workerSource(plan.modes?.[i])));
            bind(code, [gt(controller.slot),
                gt(plan.modes?.[i] === 'intrude' ? service.slot : helper.slot,'E')]);
            return thread(slot, code);
        });
        const stateWords = Array(64).fill(0);
        stateWords[0] = sim.packLumpHeader(0,0,1,0);
        stateWords[1] = plan.cursor || 0;
        const state = object(stateWords);
        bind(state, []);
        const participantSlots = (plan.order || workers.map((_,i)=>i))
            .map(i => workers[i].slot);
        const cc = participantSlots.length + 1;
        assert(cc <= 255);
        let size = 64;
        while (size < cc + 1) size *= 2;
        const listWords = Array(size).fill(0);
        listWords[0] = sim.packLumpHeader(Math.log2(size)-6,0,cc,0);
        const list = object(listWords);
        bind(list, participantSlots.map(slot => gt(slot)));
        bind(service, [gt(controller.slot),gt(state.slot,'RW'),
            gt(list.slot,'L'),gt(list.slot,'R')]);
        bind(caller, [gt(service.slot,'E'), ...(plan.peer === undefined ? [] : [gt(plan.peer)])]);
        instances.push({service,caller,helper,controller,workers,state,list});
    }
    assert(new Set(objects.map(o => o.slot)).size === objects.length, 'unique fixture slots');
    sim.withNamespaceWrite('disposable threads.runNext provisioning', () => {
        for (const o of objects) {
            sim.writeNSEntry(o.slot,o.base,o.words.length-1,0,0,1,0,0,0);
            sim.memory.set(o.words,o.base);
            if (o.typ === 'code') sim.registerNativeFaultDiagnostics(
                o.compiled.words.slice(1,1+o.compiled.lump.cw), o.base+1, true);
        }
    });
    const layout = Thread.layout(512,64);
    for (const t of objects.filter(o => o.typ === 'thread')) {
        const p = t.entry, entryGT = gt(p.slot,'E');
        sim.memory[t.base] = sim.packLumpHeader(3,64,12,2);
        sim.memory[t.base + layout.capsStart] = entryGT;
        const root = sim._formatThreadRootSentinel(t.base,layout,entryGT,{image:true});
        assert(root);
        const frame = root.frameAddress - 2;
        sim.memory[t.base+frame-1] = entryGT;
        sim.memory[t.base+frame] = sim._packFrameWordRaw(p.entryPC,1,frame);
        sim.memory[t.base+17] = sim._packProtectedIndicator(frame-2,1,{},0);
        // Private data marker outside the worker's one-word scratch area.
        sim.memory[t.base+layout.heapStart+1] = t.slot * 100;
    }
    // Start the first controller once. All later transfers must execute CHANGE.
    const first = instances[0].controller, p = first.entry;
    sim.bootComplete = true;
    sim.mElevation = false;
    sim.petNameMemory.clear();
    sim.programCapabilities = null;
    sim.cr = Array.from({length:16}, () => ({word0:0,word1:0,word2:0,word3:0,m:0}));
    const e = sim.readNSEntry(first.slot);
    sim.cr[12] = {word0:gt(first.slot),word1:e.word0_location,word2:e.word1_limit,word3:0,m:0};
    sim._installLumpHeaderContext(sim.parseGT(gt(p.slot,'E')),p.slot,
        sim.readNSEntry(p.slot),sim.parseLumpHeader(p.words[0]));
    sim._currentThreadSlot = first.slot;
    sim._liveThreadOwned = true;
    sim.pc = p.entryPC;
    // Start directly above canonical root (no disposable entry frame needed live).
    sim.sto = layout.stackEnd - 2;
    sim.memory[first.base+17] = sim._packProtectedIndicator(sim.sto,1,{},0);
    sim.halted = false;
    const handoffs = [];
    function run(until, budget = 20000) {
        for (let i = 0; i < budget && !sim.halted; i++) {
            if (until?.()) return true;
            const from = sim._currentThreadSlot, pc = sim.pc, code = sim.cr[14].word1;
            const word = sim.memory[code+1+pc] >>> 0;
            sim.step();
            if ((word >>> 27) === 4 && !sim.halted)
                handoffs.push({from,to:sim._currentThreadSlot,pc,word});
        }
        return !!until?.();
    }
    return {sim,instances,gt,layout,handoffs,run,objects};
}
module.exports = {candidate,compile,callerSource,workerSource,fixture};
