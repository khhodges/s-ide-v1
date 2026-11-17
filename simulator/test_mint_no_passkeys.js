'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Compiler = require('./cloomc_compiler');
const Contract = require('./lump-api-contract');
const Codec = require('./lump-api-codec');
const source = fs.readFileSync(__dirname + '/cloomc/mint.cloomc', 'utf8');
const mint = new Compiler().compile(source, []);
assert.deepEqual(mint.errors, []);
assert.deepEqual(mint.capabilities.map(c => c.name), [
    'SELF', 'ide.MintState', 'ide.MintScratch', 'ide.MintPool',
    'ide.MintNamespace', 'ide.MintCleaner'
]);
assert.doesNotMatch(source, /TPERM CR2, NULL|PkVerify|MintApproval|CREDENTIAL_NULL/);
assert.match(source, /TPERM CR7, EXACT, CR11/);
assert.match(source, /TODO_CREATE_SLOT_OCCUPIED/);
const typed = new Compiler().compile(`abstraction test.NoKey {
capabilities { SELF E }
method Run() -> Void {
IADD DR1, DR0, #0
RETURN
}
}`, []);
assert.deepEqual(typed.errors, []);
assert.equal(typed.compactAbi.passkey, 0);
const api = {name:'test.NoKey', passkey:0, methods:{Run:[0,[],0]}};
Contract.validate(api, {cw:3,cc:1});
const expanded = Codec.expand(api, [(3 << 10) | 1, 2, 0, 0]);
assert.equal(expanded.passkey, 0);
assert.equal(expanded.methods[0].name, 'Run');
assert.throws(() => Contract.validate({...api,passkey:2}, {cw:3,cc:1}));
console.log('PASS no-key Mint dependency/guard contract and typed ABI compile/expand');
