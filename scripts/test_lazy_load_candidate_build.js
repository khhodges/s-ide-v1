'use strict';
const assert=require('node:assert/strict');
const {compileCandidates}=require('./build-lazy-load-candidates');
const a=compileCandidates(),b=compileCandidates();
assert.deepEqual(a,b,'deterministic canonical compilation and provenance');
assert.equal(a.readyForBitstream,false,'compilation is not release evidence');
assert.equal(a.savedArtifactsModified,false);
assert.equal(a.liveBindingsModified,false);
assert.equal(a.candidates.length,7);
assert.equal(a.cleanSourceCompilation,true,'all seven source candidates must compile');
assert.equal(a.cleanCompilation,a.cleanSourceCompilation &&
    a.candidates.every(c=>!c.idePermissionErrors.length),
    'encoding alone cannot establish IDE permission acceptance');
const tunnel=a.candidates.find(c=>c.key==='tunnel');
assert.equal(tunnel.abstraction,'ide.Tunnel');
assert(tunnel.imports.includes('ide.Artix7.UART'));
assert(!tunnel.imports.includes('ide.Artix7'),'no whole-register-bank import');
assert(!tunnel.imports.includes('UART_DEV'),'no legacy shorthand import');
assert.deepEqual(tunnel.methods.map(m=>m.name),
    ['Register','Send','Receive','Fault','Fetch','Call'],'preserve existing dispatch ordinals');
assert.deepEqual(tunnel.missingMethods,['Request','PollDelivery','ReleaseDelivery']);
const hierarchy=JSON.parse(require('node:fs').readFileSync(__dirname+'/../server/ide-hierarchy.json','utf8'));
const tokens=require('../simulator/capability_tokens');
const uart={name:'ide.Artix7.UART',rights:['R','W']};
const approved={...hierarchy,definitions:{...hierarchy.definitions,'ide.Artix7.UART':['R','W']}};
assert.equal(tokens.checkLeafOwnership(uart,approved).error,null);
assert(tokens.checkLeafOwnership({...uart,rights:['R','W','E']},approved).error,
    'UART approval does not authorize expanded rights');
const absent={...approved,definitions:{...approved.definitions}};
delete absent.definitions['ide.Artix7.UART'];
assert.match(tokens.checkLeafOwnership(uart,absent).error,/no trusted permission definition/);
assert.equal(hierarchy.node,'ide','UART definition must not change IDE ownership');
assert.equal(hierarchy.definitions?.['ide.Artix7'],undefined,'no whole-bank definition');
if(!hierarchy.definitions?.['ide.Artix7.UART']) {
    assert(tunnel.idePermissionErrors.some(e=>/ide\.Artix7\.UART.*no trusted permission definition/.test(e)));
    assert.equal(a.cleanCompilation,false);
}
const manager=a.candidates.find(c=>c.key==='physical_memory_manager');
assert.deepEqual(manager.methods.map(m=>m.name),['Allocate','Release','GetInfo','CanAllocate']);
assert.deepEqual(manager.missingMethods,[]);
const sr=a.candidates.find(c=>c.key==='security_regulator');
assert.deepEqual(sr.methods.slice(0,8).map(m=>m.name),
    ['LOADM','SAVEM','SWITCHM','MintM','SetB','IncrementVersion','SetNear','SetFar']);
assert(sr.methods.slice(8,14).every(m=>m.visibility==='private'));
assert(sr.missingMethods.includes('MakeInformM'),'do not disguise missing conversion');
const mint=a.candidates.find(c=>c.key==='consolidated_mint');
assert(mint.missingMethods.includes('InstallLump'));
assert(mint.explicitlyUnsupported.includes('MakeInform'));
for(const c of a.candidates) {
    assert.match(c.sourceSha256,/^[0-9a-f]{64}$/);
    assert.deepEqual(c.compileErrors,[],'no hidden compilation failures');
    assert.match(c.binarySha256,/^[0-9a-f]{64}$/);
    assert(c.codeWords>0 && c.codeWords<c.words);
    assert.equal(c.bytes,c.words*4);
}
assert.equal(a.cleanSourceCompilation,a.candidates.every(c=>!c.compileErrors.length));
console.log('PASS candidate build audit, deterministic provenance, stable dispatch and explicit compile/readiness failures');
