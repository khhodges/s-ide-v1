'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Compiler = require('./cloomc_compiler');
const {buildLump} = require('./lump_builder');
const source = fs.readFileSync(__dirname + '/cloomc/ide.consolidatedMint.cloomc', 'utf8');
const {build} = require('../scripts/build_consolidated_mint_source');
assert.equal(source, build(), 'standalone output stays reproducible');
const r = new Compiler().compile(source, []);
assert.deepEqual(r.errors, []);
assert.equal(r.abstractionName, 'ide.consolidatedMint');
assert.deepEqual(r.methods.map(m=>m.name), ['CREATE','DESTROY','MakeOutform','MakeInform']);
assert.deepEqual(r.capabilities.map(c=>c.name), [
    'SELF','ide.MintBookkeeping','ide.MintResult','ide.Namespace','ide.PhysicalMemoryManager'
]);
assert.doesNotMatch(source, /ide\.(MintCleaner|MintState|MintScratch|PkVerify|MintApproval)\b/);
assert.doesNotMatch(source, /^create_data_allocate:/m, 'no competing private physical allocator');
for (const name of ['MakeOutform', 'MakeInform'])
    assert.match(r.methods.find(m=>m.name===name).sourceLines, /not implemented/);
const image = buildLump(r);
console.log(`PASS standalone ide.consolidatedMint; ${image.cw} code words; ${image.words.length} total words`);
