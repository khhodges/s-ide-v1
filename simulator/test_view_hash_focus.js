'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(__dirname + '/app-shell.js', 'utf8');
const start = source.indexOf('function _setViewHashWithoutFocus(');
const end = source.indexOf('function switchView(', start);
let href = 'https://example.test/simulator/';
let focused = 'programmingTargetSelect';
const pending = [], events = [], history = [];
const state = {existing: true};
const window = {
    location: {
        get href() { return href; },
        get hash() { return new URL(href).hash; },
        set hash(_) { focused = null; throw Error('Native fragment navigation stole focus'); },
    },
    history: {
        state,
        pushState(value, _, hash) {
            assert.equal(value, state);
            history.push(hash);
            href = new URL(hash, href).href;
        },
    },
    dispatchEvent: event => events.push(event),
};
const scope = {window, setTimeout: fn => pending.push(fn),
    HashChangeEvent: function(type, values) { Object.assign(this, {type}, values); }};
vm.createContext(scope);
vm.runInContext(source.slice(start, end), scope);
scope._setViewHashWithoutFocus('lumps');
assert.equal(focused, 'programmingTargetSelect');
assert.equal(window.location.hash, '#lumps');
assert.equal(events.length, 0, 'notifications retain asynchronous ordering');
pending.shift()();
assert.equal(events[0].oldURL, 'https://example.test/simulator/');
assert.equal(events[0].newURL, href);
assert.equal(events[0].type, 'hashchange');
scope._setViewHashWithoutFocus('lumps');
assert.equal(history.length, 1, 'same-view refresh must not navigate again');
assert.equal(pending.length, 0);
scope._setViewHashWithoutFocus('dashboard');
assert.deepEqual(history, ['#lumps', '#dashboard']);
assert.equal(focused, 'programmingTargetSelect');
assert.ok(source.slice(end).includes('_setViewHashWithoutFocus(viewId);'));
console.log('PASS view route updates preserve focus, history and hash notifications');
