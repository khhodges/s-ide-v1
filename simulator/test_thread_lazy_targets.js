'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const elements = {};
const alerts = [];
let writes = 0;
const scope = {
    setTimeout, clearTimeout,
    document: {
        readyState: 'loading', addEventListener() {},
        body: {appendChild(node) { elements[node.id] = node; }},
        createElement: () => ({style: {}, innerHTML: '', querySelector: () => ({}),
            remove() { delete elements[this.id]; }}),
        getElementById: id => elements[id] || null,
    },
    localStorage: {getItem: () => null},
    alert: message => alerts.push(message),
    fetch: () => { writes++; throw Error('No server requests allowed'); },
};
scope.window = scope;
vm.runInNewContext(fs.readFileSync(__dirname + '/namespace-design-v1.js', 'utf8'), scope);
const api = scope.NamespaceDesignV1;
const selected = n => ({filename: `ide.Target${n}.1.12345678.lump`,
    binaryHash: String(n).repeat(64).slice(0, 64), token: '12345678', revision: 3});
const lump = (slot, name, policy = 'Lazy') =>
    ({slot, name, kind: 'lump', policy, selection: selected(slot)});
api.state.document = {rows: [
    {slot: 3, name: 'Thread.2', kind: 'thread', words: 256},
    {slot: 4, name: 'Thread.3', kind: 'thread', words: 256},
    lump(5, 'ide.Alice'), lump(6, 'ide.Mallory'),
    lump(7, 'ide.AliceDriver'), lump(8, 'ide.MalloryDriver'),
    lump(11, 'ide.Amoeba3', 'Resident'),
    {slot: 12, name: 'ide.Unfinished', kind: 'lump', policy: 'Lazy'},
    {slot: 13, name: 'ide.Partial', kind: 'lump', policy: 'Lazy', selection: {filename: 'partial.lump'}},
    {slot: 14, name: 'Boot.Services', kind: 'namespace-reference', policy: 'Resident'},
]};
const before = JSON.stringify(api.state.document);
const targetsBefore = JSON.stringify(api.state.document.rows.filter(r => r.kind === 'lump'));
api.thread(3);
let html = elements.namespaceDesignDialog.innerHTML;
for (const id of ['preparedThreadDriver', 'preparedThreadActor']) {
    const select = html.match(new RegExp(`<select id="${id}">([\\s\\S]*?)</select>`))[1];
    for (const name of ['ide.Alice', 'ide.Mallory', 'ide.AliceDriver',
        'ide.MalloryDriver', 'ide.Amoeba3']) assert(select.includes(name), `${id}: ${name}`);
    for (const name of ['ide.Unfinished', 'ide.Partial', 'Boot.Services'])
        assert(!select.includes(name), `${id} must exclude ${name}`);
    assert(select.includes('value="" selected disabled'), 'No silent first-target default');
    assert(select.includes('Lazy') && select.includes('Resident'));
}
assert.equal(JSON.stringify(api.state.document), before, 'Opening the picker is read-only');
Object.assign(elements, {
    preparedThreadDriver: {value: '7'}, preparedThreadActor: {value: '5'},
    preparedThreadFresh: {checked: true}, preparedThreadNia: {value: '0'},
});
api.setThread(3);
assert.equal(JSON.stringify(api.state.document.rows[0].preparedThread),
    JSON.stringify({entrySlot: 7, actorSlot: 5, entryNia: 0}));
assert(api.state.dirty);
const configured = JSON.stringify(api.state.document);
api.thread(3);
html = elements.namespaceDesignDialog.innerHTML;
assert(html.includes('value="7" selected') && html.includes('value="5" selected'));
assert.equal(JSON.stringify(api.state.document), configured, 'Reopening preserves saved choices');

// The other Thread is independent, and later edits recheck target eligibility.
api.thread(4);
elements.preparedThreadDriver.value = '8';
elements.preparedThreadActor.value = '6';
api.setThread(4);
assert.equal(api.state.document.rows[1].preparedThread.entrySlot, 8);
assert.equal(api.state.document.rows[0].preparedThread.entrySlot, 7);
assert.equal(JSON.stringify(api.state.document.rows.filter(r => r.kind === 'lump')),
    targetsBefore, 'Applying Thread choices must not change policies or exact selections');
api.thread(3);
elements.preparedThreadDriver.value = '12';
const guarded = JSON.stringify(api.state.document);
api.setThread(3);
assert.equal(JSON.stringify(api.state.document), guarded);
assert.match(alerts.at(-1), /exact saved Driver and Actor/);
assert(elements.namespaceDesignDialog, 'Invalid selections leave the dialog open');
api.state.document.rows.find(r => r.slot === 7).selection = null;
api.thread(3);
assert(elements.namespaceDesignDialog.innerHTML.includes('Unavailable saved target · NS[7]'));
assert.equal(writes, 0, 'No saves, binds, compilation, or loading');
console.log('PASS Thread pickers preserve exact Lazy targets, explicit choices, and draft-only updates');
