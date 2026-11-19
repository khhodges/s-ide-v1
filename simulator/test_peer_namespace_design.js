'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const ids = {self:'a'.repeat(32), peer:'b'.repeat(32), other:'c'.repeat(32)};
const controls = {};
const host = {innerHTML:'', querySelector:k=>controls[k] ||= {}, querySelectorAll:()=>[]};
const copies = [
    {id:ids.self,name:'Boot.Services',profile:'ascending'},
    {id:ids.peer,name:'AliceMallory.Application',profile:'ascending'},
    {id:ids.other,name:'Other.Application',profile:'ascending'},
];
let saved = {slotCount:32,rows:[
    {slot:1,name:'Boot.NS',kind:'namespace',policy:'Resident',sequence:0},
    {slot:2,name:'Boot.Thread',kind:'thread',policy:'Resident',sequence:0,words:256},
    {slot:4,name:'ide.Boot',kind:'lump',policy:'Lazy',sequence:0,boot:true},
]};
const writes = [];
const elements = {};
const scope = {
    setTimeout, clearTimeout,
    document:{readyState:'loading',addEventListener(){},
        body:{appendChild(node){elements[node.id]=node;}},
        createElement:()=>({style:{},dataset:{},innerHTML:'',
            querySelector:()=>({}),remove(){delete elements[this.id];}}),
        getElementById:id=>id==='namespaceTable'?host:elements[id]||null},
    localStorage:{getItem:()=>null,setItem(){}},
    NamespaceIdeNode:{savePending:async()=>true},
    _nsRenderSavedVersionCell:()=>'<td>NA</td>',
    confirm:()=>true, alert:message=>{throw Error(message);},
    fetch:async(url, options)=>{
        if(url==='/api/namespace/design-copies')
            return {ok:true,json:async()=>({ok:true,copies})};
        if(options.method==='PUT'){
            const payload=JSON.parse(options.body);
            if (payload.bind && scope.rejectBinding)
                return {ok:false,json:async()=>({ok:false,error:scope.rejectBinding})};
            writes.push(payload);
            saved=structuredClone(payload.document);
        }
        return {ok:true,json:async()=>({ok:true,persisted:true,fingerprint:'saved',
            document:structuredClone(saved),projection:{rows:[],warnings:[]}})};
    },
    updateNamespace:()=>scope.NamespaceDesignV1.renderRows('<table><tbody>',host),
};
scope.window=scope;
for(const file of ['namespace-profile-names.js','namespace-design-v1.js'])
    vm.runInNewContext(fs.readFileSync(__dirname+'/'+file,'utf8'),scope);

(async()=>{
    const api=scope.NamespaceDesignV1;
    api.state.designId=ids.self;
    await api.load();
    api.setPeerReference(12,ids.self);
    assert(!api.state.document.rows.some(r=>r.slot===12),'self references rejected');
    api.setPeerReference(2,ids.peer);
    assert.equal(api.state.document.rows.find(r=>r.slot===2).kind,'thread');
    api.setPeerReference(12,ids.peer);
    const row=api.state.document.rows.find(r=>r.slot===12);
    assert.equal(row.kind,'namespace-reference');
    assert.equal(row.peer.designId,ids.peer);
    assert.equal(row.policy,'Resident');
    assert(!row.selection && !row.words && row.address===undefined);
    assert.match(host.innerHTML,/Resident · Peer reference \(unbound\)/);
    assert.match(host.innerHTML,/NamespaceDesignV1.save\(false\)/);
    assert(api.state.dirty);
    await api.save(false);
    assert.equal(writes.length,1);
    assert.equal(writes[0].bind,false,'design-only save must not bind');
    assert(!api.state.dirty);
    api.setPeerReference(12,ids.other);
    assert.equal(api.state.document.rows.find(r=>r.slot===12).name,'Other.Application');
    api.clear(12);
    assert(!api.state.document.rows.some(r=>r.slot===12));
    assert.match(host.innerHTML,/NamespaceDesignV1.save\(false\)/,
        'removal must remain saveable without binding');
    await api.save(false);
    assert.equal(writes.length,2);
    assert.equal(copies.length,3,'removing reference does not remove peer');
    console.log('PASS peer-reference create, retarget, clear, labels and design-only save');
    api.setPeerReference(12, ids.peer);
    const beforeFailure = JSON.stringify(saved);
    scope.rejectBinding = 'Cannot bind peer Namespace reference(s): NS[12] AliceMallory.Application.\n' +
        'Peer Namespace references are design-only and unbound. The current image builder does not implement runtime binding.';
    await api.save(true);
    const overlay = elements.namespaceDesignDialog;
    assert.match(overlay.innerHTML, /Namespace: Boot.Services/);
    assert.match(overlay.innerHTML, /NS\[12\] AliceMallory.Application/);
    assert.match(overlay.innerHTML, /does not implement runtime binding/);
    assert.match(overlay.innerHTML, /did not save or bind the Namespace/);
    assert.match(overlay.innerHTML, /IDE node setting was verified saved/);
    assert.doesNotMatch(overlay.innerHTML, /may already|status above/);
    assert.equal(JSON.stringify(saved), beforeFailure);
    const action = overlay.innerHTML.match(/onclick="([^"]+NamespaceDesignV1.save\(false\))"/)[1];
    await vm.runInNewContext(action, scope);
    assert.equal(elements.namespaceDesignDialog, undefined);
    assert.equal(writes.at(-1).bind, false);
    assert(saved.rows.some(r=>r.slot===12 && r.peer.designId===ids.peer));
    console.log('PASS named blocker, explicit save outcome and working design-only action');
})().catch(e=>{console.error(e);process.exitCode=1;});
