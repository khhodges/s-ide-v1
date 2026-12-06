'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {execFileSync}=require('node:child_process');
const {JSDOM}=require('jsdom');

// Use the real byte-derived fixture without importing the live backend.
const report=JSON.parse(execFileSync('python3',['-c',`
import json
from server.portability_evidence import compare
from server.named_diagnostic_namespaces import identifier
print(json.dumps(compare('server/lumps',identifier(0),10,'test.Requester.1.6c0c2562.lump')))
`],{encoding:'utf8'}));
const clone=x=>JSON.parse(JSON.stringify(x));
const trial=JSON.parse(fs.readFileSync('server/namespace-inspections/requester-portable-trial.json','utf8'));
const dom=new JSDOM('<body><div id="namespaceTable"></div></body>',{
    url:'https://example.test/simulator/',runScripts:'outside-only'});
const w=dom.window, requests=[], receipts=[];
w.fetch=async(url,options={})=>{
    requests.push([url,options]);
    if(options.method==='POST'){
        const input=JSON.parse(options.body);
        assert.equal(input.sha256,report.candidate.sha256);
        const receipt={...clone(report),...input,id:String(receipts.length),recordedAt:new Date().toISOString()};
        receipts.unshift(receipt);
        return {ok:true,json:async()=>({ok:true,evidence:receipt})};
    }
    return {ok:true,json:async()=>({ok:true,evidence:url.includes('trial=1')?clone(trial):url.includes('reviews=1')?clone(receipts):
        url.includes('?filename=')?clone(report):{...clone(report),candidate:null,comparisons:[]}})};
};
// This isolated component test does not start the IDE's catalog boot sequence.
const listen=w.document.addEventListener.bind(w.document);
w.document.addEventListener=(type,...args)=>type==='DOMContentLoaded'?undefined:listen(type,...args);
w.eval(fs.readFileSync('simulator/namespace-design-v1.js','utf8'));
w.document.addEventListener=listen;
const api=w.NamespaceDesignV1;
api.state.document={rows:[{slot:10,kind:'lump',name:'test.Requester'}]};
api.state.inspection={id:report.namespace,name:'NamespaceOne'};
const before=JSON.stringify(api.state.document);
const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
(async()=>{
    await api.portability(10);
    assert.match(w.document.body.textContent,/Assigned: test.Requester/);
    assert.match(w.document.body.textContent,/unavailable · choose a candidate/);
    const offline=w.document.querySelector('[data-testid=requester-offline-trial]');
    assert.match(offline.textContent,/One-LUMP offline trial · blocked/);
    assert.match(offline.textContent,/test.Installed, test.SystemThread, test.Progress, test.Setup/);
    assert.match(offline.textContent,/Overlaps test.Worker at slot 11/);
    assert.match(offline.textContent,/Execution: not tested/);
    const select=w.document.querySelector('#portabilityCandidate');
    select.value=report.candidate.filename;
    select.dispatchEvent(new w.Event('change'));
    await tick();
    const summary=w.document.querySelector('[data-testid=portability-summary]').textContent;
    assert.match(summary,/Instructionsmatch193193193/);
    assert.match(summary,/Embedded API framediffer01780/);
    assert.match(w.document.body.textContent,/Live RAM \/ board observation · unavailable/);
    w.document.querySelector('[data-note=allowedChanges]').value='API packaging only';
    w.document.querySelector('#retainPortability').click();
    await tick();
    assert.equal(receipts.length,1);
    assert.deepEqual(receipts[0].allowedChanges,['API packaging only']);
    assert(w.document.querySelector('#retainPortability').disabled);
    assert.match(w.document.body.textContent,/Retained evidence only/);
    w.document.querySelector('#nsDraftClose').click();
    await api.portability(10);
    const saved=w.document.querySelector('#retainedPortability');
    saved.value='0'; saved.dispatchEvent(new w.Event('change'));
    assert.match(w.document.querySelector('[data-testid=portability-summary]').textContent,/Instructionsmatch193193193/);
    assert(w.document.querySelector('[data-note=allowedChanges]').readOnly);
    assert.equal(JSON.stringify(api.state.document),before);
    assert(requests.every(([url])=>url.includes('/portability')));
    // Missing evidence and error states do not invent identities.
    w.document.querySelector('#nsDraftClose').click();
    w.fetch=async()=>({ok:false,json:async()=>({ok:false,error:'Candidate no longer available'})});
    await api.portability(10);
    assert.match(w.document.body.textContent,/Evidence request failed: Candidate no longer available/);
    assert.equal(JSON.stringify(api.state.document),before);
    console.log('PASS portability inspection: exact byte summaries, missing evidence, retention, reload and unchanged assignments');
    w.close();
})().catch(error=>{console.error(error);w.close();process.exitCode=1;});
