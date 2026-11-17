'use strict';
const assert = require('node:assert/strict');
const Simulator = require('./simulator');
for (const kind of ['ok', 'null', 'no_m', 'other_cr', 'other_word', 'wrong_thread',
    'bad_base', 'bad_limit', 'bad_header', 'bad_seal', 'stale', 'far', 'outform']) {
    const s = new Simulator();
    s.withNamespaceWrite('isolated tuple SAVE test', () => {
        s.writeNSEntry(1, 0, 255, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(2, 1024, 255, 0, 0, 1, 0, 0, 0);
    });
    s.memory[0] = 0xf900820c;
    const thread = s.createGT(0, 1, {R: 1, W: 1}, 1);
    s.cr[12] = {word0: thread, word1: 0, word2: 255, word3: 0, m: 0};
    s.cr[5] = {word0: thread, word1: 18, word2: 193, word3: 0, m: 1};
    s.cr[1] = {word0: kind === 'null' ? 0 : 0x8409002a,
        word1: 0, word2: 0, word3: 0, m: 0};
    if (kind === 'no_m') s.cr[5].m = 0;
    if (kind === 'other_cr') s.cr[7] = {...s.cr[5]};
    if (kind === 'wrong_thread') s.cr[12].word0 = s.createGT(0, 2, {R: 1}, 1);
    if (kind === 'bad_base') s.cr[5].word1++;
    if (kind === 'bad_limit') s.cr[5].word2++;
    if (kind === 'bad_header') s.memory[0] = 0;
    if (kind === 'bad_seal') s.memory[s._nsSlotBase(1) + 2] ^= 1;
    if (kind === 'stale') s.cr[5].word0 ^= 1 << 16;
    if (kind === 'far') s.cr[5].word2 |= 0x80000000;
    if (kind === 'outform') s.cr[5].word0 = (thread & ~(3 << 25)) | (2 << 25);
    s.bootComplete = true;
    s.mElevation = false;
    s._resolveDeclaredSlot = () => {throw Error('SAVE must not Lazy Load');};
    const memory = s.memory.slice();
    const source = {...s.cr[1]};
    const dest = kind === 'other_cr' ? 7 : 5;
    let fault;
    s.on('fault', e => {fault = e;});
    const result = s._execSave({crSrc: dest, crDst: 1, imm: kind === 'other_word' ? 1 : 0});
    assert.equal(s.cr[dest].m, 0, kind);
    assert.deepEqual(s.cr[1], source);
    if (['ok', 'null'].includes(kind)) {
        assert(result, JSON.stringify(fault));
        assert(!fault);
        assert.equal(s.memory[18], (source.word0 & 0x7fffffff) >>> 0);
    } else {
        assert(fault, kind);
        assert.equal(result, null);
        assert.deepEqual(s.memory, memory, kind);
    }
}
console.log('PASS: reserved tuple SAVE, identity/bounds rejection, no LL and M consumption');
