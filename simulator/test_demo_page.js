'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(path.join(__dirname, 'demo.html'), 'utf8');
const js = fs.readFileSync(path.join(__dirname, 'demo.js'), 'utf8');

// 1. Static checks: lab.cloomc.org links & security wording compliance
assert.match(html, /https:\/\/lab\.cloomc\.org\/simulator\//, 'Must link to https://lab.cloomc.org/simulator/');
assert.match(html, /https:\/\/lab\.cloomc\.org\/simulator\/#tutorial\?lesson=fpgathreads/, 'Must link to 3-Thread FPGA tutorial');
assert.match(html, /https:\/\/lab\.cloomc\.org\/fpga/, 'Must link to https://lab.cloomc.org/fpga');
assert.doesNotMatch(html + js, /\b(unforgeable|impossible|guaranteed)\b/i, 'Must not use prohibited absolute security claims');
const visibleHtml = html.replace(/<script[\s\S]*?<\/script>/gi, '');
assert.doesNotMatch(visibleHtml, /\btokens?\b/i, 'Demo UI must not display token jargon');

// 2. Functional test of all 4 guided steps with a minimal DOM + mock/real engine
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

global.document = {
    getElementById: getNode,
    createElement: () => ({ className: '', textContent: '' }),
    addEventListener: () => {}
};
global.window = global;

// Lightweight simulator harness matching ChurchSimulator / ChurchAssembler / ChurchREPL contracts
global.ChurchSimulator = class {
    constructor() {
        this.bootComplete = false;
        this.faulted = false;
        this.faultReason = null;
        this.CR = Array.from({ length: 16 }, () => ({ word0: 0, word1: 0, word2: 0, word3: 0 }));
        this._lastWords = [];
    }
    hardReset() { this.bootComplete = false; this.faulted = false; this.faultReason = null; }
    _bootStep() { this.bootComplete = true; }
    loadProgram(words) { this._lastWords = words; }
    step() {
        if (this._lastWords[0] === 'DREAD_NULL') {
            this.faulted = true;
            this.faultReason = 'NULL_CAPABILITY';
            return { fault: 'NULL_CAPABILITY' };
        }
        return { ok: true };
    }
};
global.ChurchAssembler = class {
    assemble(src) {
        if (src.includes('DREAD')) return { words: ['DREAD_NULL'] };
        return { words: ['IADD'] };
    }
};
global.ChurchREPL = class {
    constructor() { this.variables = {}; }
    execute(expr) {
        if (expr.startsWith('let ')) {
            const [name, rhs] = expr.slice(4).split('=').map(s => s.trim());
            const val = rhs === '1337' ? 1337 : (rhs === 'secret + 63' ? (this.variables.secret || 0) + 63 : Number(rhs));
            this.variables[name] = val;
            return { type: 'result', text: `${name} = ${val}`, value: val };
        }
        return { type: 'result', text: expr };
    }
};

const ChurchDemo = require('./demo.js');
ChurchDemo.init();
assert.strictEqual(ChurchDemo._state.booted, true, 'Demo must boot simulator on init');

ChurchDemo.runStep1();
assert.strictEqual(ChurchDemo._state.activeThread, 'boot');

ChurchDemo.runStep2();
assert.strictEqual(ChurchDemo._state.activeThread, 't2');
assert.strictEqual(getNode('hpX').textContent, '42', 'Step 2 must compute 6 x 7 = 42 on Thread.2');

ChurchDemo.runStep3();
assert.strictEqual(ChurchDemo._state.activeThread, 't3');
assert.strictEqual(ChurchDemo._state.repl.variables.secret, 1337, 'Step 3 must store secret = 1337 in Thread.3');
assert.strictEqual(ChurchDemo._state.repl.variables.total, 1400, 'Step 3 must compute total = 1400 in Thread.3');
assert.strictEqual(getNode('hpX').textContent, '42', 'Thread.2 stack must remain untouched at 42');

ChurchDemo.runStep4();
assert.strictEqual(getNode('attackBanner').classList.contains('visible'), true, 'Step 4 must reveal hardware fault proof banner');
assert.match(getNode('attackBanner').innerHTML, /NULL_CAPABILITY/);
assert.match(getNode('attackBanner').innerHTML, /secret = 1337/);
assert.doesNotMatch(getNode('attackBanner').innerHTML, /\btokens?\b/i, 'Attack banner must not display token jargon');
assert.strictEqual(ChurchDemo._state.repl.variables.secret, 1337, 'Thread.3 secret must survive attack intact');
assert.strictEqual(ChurchDemo._state.hp.stack[0], 42, 'Thread.2 stack must survive attack intact');

console.log('test_demo_page: ALL PASSED');
