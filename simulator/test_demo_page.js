'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, 'demo.html'), 'utf8');
const js = fs.readFileSync(path.join(__dirname, 'demo.js'), 'utf8');

// 1. Static checks: lab.cloomc.org links, no token jargon, security wording compliance
assert.match(html, /https:\/\/lab\.cloomc\.org\/simulator\//, 'Must link to https://lab.cloomc.org/simulator/');
assert.match(html, /https:\/\/lab\.cloomc\.org\/simulator\/#tutorial\?lesson=fpgathreads/, 'Must link to 3-Thread FPGA tutorial');
assert.match(html, /https:\/\/lab\.cloomc\.org\/fpga/, 'Must link to https://lab.cloomc.org/fpga');
assert.doesNotMatch(html + js, /\b(unforgeable|impossible|guaranteed)\b/i, 'Must not use prohibited absolute security claims');
const visibleHtml = html.replace(/<script[\s\S]*?<\/script>/gi, '');
assert.doesNotMatch(visibleHtml, /\btokens?\b/i, 'Demo UI must not display token jargon');
assert.doesNotMatch(html, /hoverLumpModal|onmouseenter=/, 'Thread card popups must require click, not hover');
assert.match(html, /Click for CLOOMC/, 'Thread cards should label click-to-open popups');

// 2. End-to-end test of all 4 guided steps against the REAL browser simulator,
//    assembler, and Pure Math REPL (with a strict 5s timeout to catch any hang).
const nodes = new Map();
function getNode(id) {
    if (!nodes.has(id)) {
        const classes = new Set();
        nodes.set(id, {
            id,
            textContent: '',
            innerHTML: '',
            value: '',
            scrollTop: 0,
            scrollHeight: 0,
            children: [],
            attributes: {},
            setAttribute(k, v) { this.attributes[k] = v; },
            classList: {
                add: (...c) => c.forEach(x => classes.add(x)),
                remove: (...c) => c.forEach(x => classes.delete(x)),
                toggle: (c, f) => (f === undefined ? (classes.has(c) ? classes.delete(c) : classes.add(c)) : (f ? classes.add(c) : classes.delete(c))),
                contains: (c) => classes.has(c)
            },
            appendChild(el) { this.children.push(el); return el; }
        });
    }
    return nodes.get(id);
}

const ctx = vm.createContext({
    console, Math, Number, String, Object, Array, RegExp, Date, Error, TypeError, RangeError,
    JSON, parseInt, parseFloat, isNaN, isFinite,
    Uint32Array, Int32Array, Uint8Array, Float64Array, Map, Set, BigInt, Promise,
    setTimeout, clearTimeout,
    performance: { now: () => Date.now() }
});
ctx.window = ctx;
ctx.globalThis = ctx;
ctx.document = {
    getElementById: getNode,
    querySelector: () => null,
    querySelectorAll: () => [],
    createElement: () => ({ className: '', textContent: '' }),
    addEventListener: () => {}
};

const scripts = [
    'abstractions.js',
    'system_abstractions.js',
    'device_abstractions.js',
    'abstract_gt_manager.js',
    'thread_design.js',
    'architecture_contracts.js',
    'idx1.js',
    'idx1-execution-envelope.js',
    'idx1-memory.js',
    'idx1-runtime.js',
    'simulator.js',
    'capability_tokens.js',
    'assembler.js',
    'repl.js',
    'demo-cloomc.js',
    'demo.js'
];
for (const file of scripts) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, file), 'utf8'), ctx, { filename: file });
}

vm.runInContext(`
    ChurchDemo.init();
    ChurchDemo.runStep1();
    ChurchDemo.runStep2();
    ChurchDemo.runStep3();
    ChurchDemo.runStep4();
`, ctx, { timeout: 5000 });

const state = vm.runInContext('ChurchDemo._state', ctx);
assert.strictEqual(state.booted, true, 'Demo must boot simulator on init');
assert.strictEqual(state.sim.bootComplete, true, 'Real 3-instruction hardware boot must complete (sim.bootComplete === true)');
assert.strictEqual(getNode('hpX').textContent, '42', 'Step 2 must compute 6 x 7 = 42 on Thread.2 via real CALL into calculator.Pocket');
assert.strictEqual(state.repl.variables.secret, 1337, 'Step 3 must store secret = 1337 in Thread.3 via real CALL into PureMath');
assert.strictEqual(state.repl.variables.total, 1400, 'Step 3 must compute total = 1400 in Thread.3 via real CALL into PureMath');
assert.strictEqual(getNode('attackBanner').classList.contains('visible'), true, 'Step 4 must reveal hardware fault proof banner');
assert.match(getNode('attackBanner').innerHTML, /NULL_CAP/);
assert.match(getNode('attackBanner').innerHTML, /secret = 1337/);
assert.doesNotMatch(getNode('attackBanner').innerHTML, /\btokens?\b/i, 'Attack banner must not display token jargon');
assert.strictEqual(state.hp.stack[0], 42, 'Thread.2 stack must survive attack intact');
assert(state.totalCloomcLines >= 25, `Expected real CLOOMC execution (>=25 lines), got ${state.totalCloomcLines}`);
assert(state.totalSimSteps >= 80, `Expected real capability-gated simulator cycles (>=80), got ${state.totalSimSteps}`);

// 3. Test detailed Pet-Named CLOOMC popup with real Church capability instructions
vm.runInContext(`ChurchDemo.openLumpModal('boot');`, ctx);
assert.strictEqual(getNode('lumpModalBackdrop').classList.contains('open'), true);
assert.match(getNode('lumpModalTitle').textContent, /Boot\.Thread/);
assert.match(getNode('lumpModalFullCode').innerHTML, /\.pet bootEntry/);
assert.match(getNode('lumpModalFullCode').innerHTML, /CHANGE bootEntry/);
assert.match(getNode('lumpModalLiveCode').innerHTML, /LOAD   bootEntry, namespaceTbl, #2/);

vm.runInContext(`ChurchDemo.openLumpModal('t2');`, ctx);
assert.match(getNode('lumpModalTitle').textContent, /calculator\.Pocket/);
assert.match(getNode('lumpModalFullCode').innerHTML, /LOAD   pocketCap, clist, #1/);
assert.match(getNode('lumpModalFullCode').innerHTML, /TPERM  pocketCap, E/);
assert.match(getNode('lumpModalFullCode').innerHTML, /CALL   pocketCap, #3/);
assert.match(getNode('lumpModalFullCode').innerHTML, /RETURN #4095/);
assert.match(getNode('lumpModalLiveCode').innerHTML, /TPERM foreignMem, NULL/);
assert.match(getNode('lumpModalLiveCode').innerHTML, /DREAD zero, foreignMem, #0/);

vm.runInContext(`ChurchDemo.openLumpModal('t3');`, ctx);
assert.match(getNode('lumpModalTitle').textContent, /Pure Math/);
assert.match(getNode('lumpModalFullCode').innerHTML, /LOAD   mathCap, clist, #1/);
assert.match(getNode('lumpModalFullCode').innerHTML, /CALL   mathCap, #1/);
assert.match(getNode('lumpModalLiveCode').innerHTML, /TPERM  heap, RW/);
assert.match(getNode('lumpModalLiveCode').innerHTML, /CALL   mathCap, #1/);

vm.runInContext(`ChurchDemo.closeLumpModal();`, ctx);
assert.strictEqual(getNode('lumpModalBackdrop').classList.contains('open'), false);

console.log(`test_demo_page (real CLOOMC + real simulator + real REPL + LUMP modals): ALL PASSED (${state.totalCloomcLines} CLOOMC lines, ${state.totalSimSteps} simulator cycles)`);
