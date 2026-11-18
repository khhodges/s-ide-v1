'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {compileSource, buildArtifacts} = require('./build_amoeba_flag');
const source = fs.readFileSync(path.join(__dirname, '../simulator/cloomc/amoeba_instances.cloomc'), 'utf8');
for (const name of ['ThreadA','ThreadB','FlagStateA','FlagEntriesA',
    'FlagStateB','FlagEntriesB','EntryA','EntryB']) {
    const old = source.replace(`ide.${name}`, `app.${name}`);
    assert.throws(() => compileSource(old, true), /Foreign leaf.*no trusted permission definition/);
}
const artifacts = buildArtifacts();
for (const a of artifacts) {
    for (const cap of a.api.capabilities.slice(1)) {
        assert.match(cap.canonical_leaf, /^ide\.[^.]+$/);
    }
}
assert.deepEqual(artifacts[0].api.capabilities.map(c=>c.rights.join('')),
    ['E','','','RW','LS','RW','LS','E','E','']);
assert.deepEqual(artifacts[1].api.capabilities.map(c=>c.rights.join('')),['E','E']);
console.log('PASS release ownership checks, all eight foreign-import regressions, and unchanged grants');
