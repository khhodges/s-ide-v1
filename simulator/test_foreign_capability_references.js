'use strict';
const assert = require('node:assert/strict');
const Tokens = require('./capability_tokens');
const config = {node: 'ide', aliases: {Peer: 'test.LazyPeer'},
    definitions: {'remote.Writer': ['W']}};
const before = JSON.stringify(config);
for (const cap of [
    {name: 'test.LazyPeer', rights: ['E']},
    {name: 'remote.Writer', rights: ['R', 'W']},
    {name: 'test.SystemThread', rights: []},
    {name: 'Peer', rights: ['E']},
]) {
    const reference = Tokens.checkCapabilityReference(cap, config);
    assert.equal(reference.error, null);
    assert.equal(reference.ownership, 'foreign');
    assert.match(Tokens.checkLeafOwnership(cap, config).error, /Foreign leaf/);
}
assert.equal(Tokens.checkCapabilityReference({name: 'Peer', rights: ['E']},
    config).canonical, 'test.LazyPeer');
assert.equal(Tokens.checkCapabilityReference({name: 'test.LazyPeer', rights: ['E']},
    null).error, null, 'fully named references need no local ownership node');
assert(Tokens.checkCapabilityReference({name: 'Unqualified', rights: ['E']}, null).error);
assert(Tokens.checkCapabilityReference({name: 'test..Peer', rights: ['E']}, config).error);
assert(Tokens.checkCapabilityReference({name: 'test.Peer', rights: ['K']}, config).error);
assert(Tokens.checkCapabilityReference({name: 'Peer', N: 'other.Peer#1',
    rights: ['E']}, config).error, 'explicit identity may not contradict a trusted alias');
assert.match(Tokens.checkCapabilityReference({name: 'SELF', rights: ['R']},
    config).error, /compiler-owned E/);
assert.equal(JSON.stringify(config), before, 'references never provision definitions');
console.log('PASS foreign references are not definition authoring or runtime grants');
