'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const source = fs.readFileSync(path.join(__dirname, 'hp35.js'), 'utf8');

function makeButton(mode) {
    return {
        dataset: { mode },
        classList: {
            toggle(name, value) {
                if (name === 'active') this.active = value;
            },
            active: false
        },
        setAttribute() {}
    };
}

function loadHp35(savedMode) {
    const storage = new Map(savedMode ? [['cm-hp35-execution-target', savedMode]] : []);
    const buttons = ['simulator', 'fpga', 'js'].map(makeButton);
    const targetPanel = {
        querySelectorAll(selector) {
            return selector === '.hp35-mode-btn' ? buttons : [];
        },
        querySelector() { return null; }
    };
    const container = {
        querySelector(selector) {
            return selector === '#hp35TargetPanel' ? targetPanel : null;
        },
        querySelectorAll(selector) {
            return selector === '.hp35-mode-btn' ? buttons : [];
        }
    };
    const sandbox = {
        console,
        Date,
        Math,
        Set,
        String,
        Number,
        Array,
        Object,
        Promise,
        Error,
        setInterval: () => 1,
        clearInterval() {},
        setTimeout() {},
        document: {
            getElementById(id) {
                return id === 'hp35Container' ? container : null;
            }
        },
        localStorage: {
            getItem(key) { return storage.get(key) || null; },
            setItem(key, value) { storage.set(key, String(value)); }
        }
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    vm.runInNewContext(source, sandbox, { filename: 'hp35.js' });
    sandbox.renderHP35Display();
    return { sandbox, storage, buttons };
}

const restored = loadHp35('fpga');
assert.strictEqual(restored.buttons[1].classList.active, true,
    'the last selected FPGA target should be restored after reload');
assert.strictEqual(restored.buttons[0].classList.active, false);

const defaulted = loadHp35('unknown-mode');
assert.strictEqual(defaulted.buttons[0].classList.active, true,
    'invalid saved preferences should safely default to Simulator (Pocket)');

const changed = loadHp35();
changed.sandbox.hp35SetMode('fpga');
assert.strictEqual(changed.storage.get('cm-hp35-execution-target'), 'fpga',
    'selecting a target should save it for the next visit');
changed.sandbox.hp35SetMode('simulator');
assert.strictEqual(changed.storage.get('cm-hp35-execution-target'), 'simulator');

console.log('test_hp35_mode_persistence: ALL PASSED');
