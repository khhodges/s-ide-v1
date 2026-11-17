'use strict';
const assert = require('node:assert/strict');
const {encodeInstallRecord,decodeInstallRecord} = require('./lazy-install-record');
// This is a fixture-only profile, not approval for any build/deployment profile.
const options={maxWords:128,supportedProfiles:new Set([0x12345678])};
const input={namespace:[1,2,3,4],slot:9,generation:511,
    session:[0xabcdef01,2],request:7,profile:0x12345678,
    payload:[0xf8000000,0,0xffffffff,0x12345678],plan:[9,511]};
const encoded=encodeInstallRecord(input,options);
const decoded=decodeInstallRecord(encoded,options);
for(const key of Object.keys(input)) assert.deepEqual(decoded[key],input[key]);
assert(Object.isFrozen(decoded.payload));
assert.throws(()=>decodeInstallRecord(encoded,{maxWords:128}),/supportedProfiles/);
assert.throws(()=>decodeInstallRecord(encoded,{...options,maxWords:32}),/capacity/);
assert.throws(()=>decodeInstallRecord(encoded,{...options,supportedProfiles:new Set([1])}),/profile/);
for(const [offset,value] of [[0,0],[1,2],[2,0xffffffff],[3,0xffffffff],
    [8,1],[9,512],[12,0],[14,0xffffffff],[15,1],[24,1],[31,1],[32,42],[16,42]]) {
    const bad=Buffer.from(encoded);bad.writeUInt32BE(value,offset*4);
    assert.throws(()=>decodeInstallRecord(bad,options),`word ${offset}`);
}
for(const bytes of [encoded.subarray(0,100),encoded.subarray(0,-1),
    Buffer.concat([encoded,Buffer.alloc(4)])])
    assert.throws(()=>decodeInstallRecord(bytes,options));
for(const patch of [{session:[0,0]},{slot:2},{generation:512},{request:0},
    {profile:0},{namespace:[1]},{payload:[]},{payload:[-1]},{plan:[2**32]}])
    assert.throws(()=>encodeInstallRecord({...input,...patch},options));
// Changing the bytes AND digest can pass this codec: it is not authentication.
const replacement=encodeInstallRecord({...input,payload:[42,43]},options);
assert.deepEqual(decodeInstallRecord(replacement,options).payload,[42,43]);
assert(!('admitted' in decoded) && !('authenticated' in decoded));
console.log('PASS decoded installation record: bounds, reserved words, profiles, digest, immutable copies; not authentication');
