'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const text=fs.readFileSync('simulator/namespace-design-v1.js','utf8');
const context={globalThis:{},console};
vm.runInNewContext(text,context);
const api=context.globalThis.NamespaceDesignV1;
assert(api);
// The save/duplicate guards must run before any writer or DOM-dependent action.
api.state.inspection={name:'NamespaceOne'};
api.state.active=false;
const document={getElementById:()=>null};
context.document=document;
// Guard execution is also covered by route rejection in the Python suite.
assert.match(api.save.toString(),/state\.inspection/);
assert.match(api.duplicateNamespace.toString(),/state\.inspection/);
api.duplicateNamespace();
assert.match(api.state.error,/Nothing was duplicated/);
api.save().then(()=>assert.match(api.state.error,/Nothing was saved or bound/)).catch(error=>{
    console.error(error);process.exitCode=1;
});
assert.match(text,/state\.inspection = data\.inspection \|\| null/);
assert.match(text,/Absent|row\.residency/);
const shared={};
vm.runInNewContext(fs.readFileSync('simulator/namespace-selection.js','utf8'),{globalThis:shared});
assert.equal(shared.NamespaceSelection.select('namespace:copy:'+'a'.repeat(32)),true);
assert.equal(shared.NamespaceSelection.select('namespace:copy:'+'b'.repeat(32)),true);
console.log('Named diagnostic selection and read-only guard contracts passed');
