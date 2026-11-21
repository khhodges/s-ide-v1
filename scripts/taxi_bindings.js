#!/usr/bin/env node
'use strict';
// Provisioning map of the isolated taxi demonstration, read back from a freshly
// provisioned simulator: Namespace slots, each program's C-list rows, the two Thread
// objects and the initial scheduler state. Nothing is written by hand, so the map
// cannot drift from what the native programs actually run against.
const {fixture, SLOT, BASE} = require('../simulator/taxi_fixture');

const COUNT = 6;
const GROUPED = new Set(['task', 'own', 'gate']);
const hex = w => '0x' + (w >>> 0).toString(16).padStart(8, '0');
const rightsOf = p => ['R', 'W', 'X', 'L', 'S', 'E'].filter(x => p[x]).join('');
const programKey = key => /^root\d$/.test(key) ? 'root' : /^task\d$/.test(key) ? 'task' : key;

function roles() {
    const rows = [];
    for (const [name, slot] of Object.entries(SLOT)) {
        if (GROUPED.has(name)) for (let i = 0; i < COUNT; i++) rows.push([`${name}${i}`, slot + i]);
        else rows.push([name, slot]);
    }
    return new Map(rows.map(([role, slot]) => [slot, role]).sort((a, b) => a[0] - b[0]));
}

// `artifacts` is the packaged programs.json; `apis` maps program key -> its api.json.
function bindings(artifacts, apis) {
    const f = fixture({artifacts});
    const s = f.s, names = roles();
    const words = (base, count) => Array.from(s.memory.slice(base, base + count));
    const namespace = [...names].map(([slot, role]) => {
        const entry = s.readNSEntry(slot);
        return {slot, role, base: entry.word0_location, limit: entry.word1_limit};
    });
    const programs = Object.entries(f.installed).map(([key, p]) => {
        const api = apis[programKey(key)];
        const rows = p.base + p.a.words.length - p.a.cc;
        return {key, abstraction: api.name, slot: p.slot, base: p.base, words: p.a.words.length,
            codeWords: p.a.cw, capabilityRows: p.a.cc,
            clist: api.capabilities.map((cap, row) => {
                const declared = {name: cap.name, rights: cap.rights.join('')};
                const word = s.memory[rows + row] >>> 0;
                if (!word) return {row, ...declared, bound: null};
                const gt = s.parseGT(word);
                return {row, ...declared, bound: {gt: hex(word), slot: gt.index, role: names.get(gt.index) || null,
                    rights: rightsOf(gt.permissions)}};
            })};
    });
    const threads = [0, 1].map(i => {
        const base = BASE['thread' + i], root = f.installed['root' + i];
        return {taxi: i, slot: SLOT['thread' + i], base, words: 512, root: `root${i}`, rootSlot: root.slot,
            capabilityHomes: [0, 1].map(h => hex(s.memory[base + f.layout.capsStart + h])),
            startsAt: i === 0 ? {program: 'root0', pc: root.entry}
                : {program: 'root1', pc: root.entry, via: 'prepared root frame installed by the isolated fixture'}};
    });
    const scheduler = {slot: SLOT.state, base: BASE.state, strideWords: 8,
        recordFields: ['status', 'priority', 'waitEvent', 'observedGeneration', 'trips', 'busy', 'publicationSequence', 'reserved'],
        statusCodes: {0: 'unused', 1: 'ready', 2: 'assigned', 3: 'waiting', 4: 'complete'},
        records: Array.from({length: COUNT}, (_, i) => ({task: i, words: words(BASE.state + i * 8, 8)})),
        publicationCounter: {offset: 60, value: s.memory[BASE.state + 60]}};
    const taskState = Array.from({length: COUNT}, (_, i) => ({task: i, slot: SLOT.own + i, base: BASE.own + i * 64,
        fields: ['taskId', 'waitEvent', 'observedGeneration', 'processedChanges'], words: words(BASE.own + i * 64, 4)}));
    const events = {slot: SLOT.events, base: BASE.events,
        generations: {1: 'TOD tick', 2: 'Button click', 3: 'UART/Ethernet receive', 4: 'LED command ready (internal)',
            5: 'Transmit ready', 6: 'LED updated (internal)'},
        mailboxWords: {8: 'latest LED command value, written with event 3', 9: 'transmit-ready flag, written with event 5'},
        deviceWritable: {generations: [1, 2, 3, 5], mailboxWords: [8, 9]}};
    const output = {slot: SLOT.output, base: BASE.output, words: {
        0: 'TOD changes processed', 1: 'button changes processed', 2: 'LED state (0 or 1)',
        3: 'UART/Ethernet receive changes processed', 5: 'Transmit changes processed (LED updated or transmit ready)',
        7: 'LED command mailbox (written by the Button and receive tasks)', 10: 'acknowledgements sent',
        11: 'LED state carried by the latest acknowledgement'}};
    const display = {slot: SLOT.display, base: BASE.display, words: {
        4: 'MMI responses', '12..17': 'scheduler status of tasks 0..5, copied by the MMI task'}};
    return {status: 'isolated-native-demonstration', installed: false, namespace, programs, threads, layout: f.layout,
        scheduler, taskState, events, output, display};
}

module.exports = {bindings, programKey};
