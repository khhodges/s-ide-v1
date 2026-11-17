'use strict';
const assert = require('node:assert/strict');
const Simulator = require('./simulator');

for (const kind of ['outform', 'null', 'inform', 'bounds', 'stale', 'malformed', 'protected']) {
    const s = new Simulator();
    s.withNamespaceWrite('isolated tuple test', () => {
        s.writeNSEntry(1, 0, 255, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(2, 1024, 63, 0, 0, 1, 7, 0, 0);
    });
    s.memory[0] = 0xf900820c;
    s.bootComplete = true;
    s.mElevation = false;
    const thread = s.createGT(0, 1, {R: 1, W: 1}, 1);
    s.cr[12] = {word0: thread, word1: 0, word2: 255, word3: 0, m: 0};
    s.cr[5] = {word0: thread, word1: 18, word2: 193, word3: 0, m: 1};
    s.cr[1] = {word0: 123, word1: 9999, word2: 999, word3: 12, m: 0};
    const value = kind === 'null' ? 0 : kind === 'inform' || kind === 'stale'
        ? s.createGT(kind === 'stale' ? 6 : 7, 2, {R: 1}, 1)
        : kind === 'malformed' ? 0x5c09002a : 0x8409002a;
    s.memory[18 + 3] = value;
    // Never consult host names/binding maps or the Lazy Load resolver for Outform data.
    s._resolveDeclaredSlot = () => { throw Error('unexpected declared-slot resolution'); };
    if (kind === 'inform' || kind === 'stale')
        delete s._resolveDeclaredSlot;
    let fault;
    s.on('fault', e => { fault = e; });
    const before = {...s.cr[1]};
    const result = s._execLoad({crSrc: 5, crDst: kind === 'protected' ? 6 : 1,
        imm: kind === 'bounds' ? 194 : 3});
    assert.equal(s.cr[5].m, 0);
    if (['bounds', 'stale', 'malformed', 'protected'].includes(kind)) {
        assert(fault, kind);
        assert.equal(result, null);
        assert.deepEqual(s.cr[1], before);
    } else {
        assert(!fault, JSON.stringify(fault));
        assert(result);
        assert.equal(s.cr[1].word0 >>> 0, value >>> 0);
        if (kind !== 'inform') {
            assert.equal(s.cr[1].word1, 0);
            assert.equal(s.cr[1].word2, 0);
            assert.equal(s.cr[1].word3, 0);
        }
    }
    assert.equal(s.memory[21] >>> 0, value >>> 0, 'LOAD does not clear arbitrary sources');
}
console.log('PASS: CR5 tuple LOADM exact readback, no Lazy Load, validation and M consumption');
