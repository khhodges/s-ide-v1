'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {JSDOM}=require('jsdom');
const evidence=JSON.parse(fs.readFileSync('server/heap-counter-review/evidence.json','utf8'));
const dom=new JSDOM('<body><div id="namespaceHeaderStatus"></div></body>',
    {url:'https://example.test/simulator/',runScripts:'outside-only'});
const w=dom.window, requests=[];
// Do not run catalog startup in a component test.
const listen=w.document.addEventListener.bind(w.document);
w.document.addEventListener=(type,...args)=>type==='DOMContentLoaded'?undefined:listen(type,...args);
w.eval(fs.readFileSync('simulator/namespace-design-v1.js','utf8'));
w.document.addEventListener=listen;
w.NamespaceProfileNames={label:()=> 'New Layout'};
w.fetch=async(url,options)=>{
    requests.push({url,options});
    return {ok:true,json:async()=>({ok:true,evidence})};
};
(async()=>{
    const api=w.NamespaceDesignV1;
    api.state.document={rows:[{slot:10,name:'Historical.Requester'}]};
    api.state.dirty=true; // Inspecting must not require saving or replace drafts.
    const before=JSON.stringify(api.state), storage=JSON.stringify(w.localStorage);
    api.refreshHeader();
    assert.equal(w.document.querySelector('#heapCounterReview').textContent,'Review historical Counter v1');
    w.document.querySelector('#heapCounterReview').click();
    await new Promise(resolve=>setTimeout(resolve,0));
    const view=w.document.querySelector('[data-testid="heap-counter-review"]');
    assert(view);
    assert(view.textContent.includes('Historical v1 evidence, not the current Counter.'));
    for(const text of ['heap.counter','Dependencies: unbound','Execution: not tested',
        '512 words','2048 decoded bytes','Count','Thread trust domain','fresh-session',
        'DR1','DR2', evidence.artifact.filename,evidence.artifact.binarySha256,evidence.sourceSha256])
        assert(view.textContent.includes(text),text);
    assert(view.textContent.includes(evidence.source));
    assert.equal(view.querySelectorAll('input,textarea,select,button').length,0);
    const costs=w.document.querySelector('[data-testid="heap-counter-costs"]').textContent;
    assert(costs.includes('embeddedSource2721088'));
    assert(costs.includes('clist28'));
    assert.equal(JSON.stringify(api.state),before);
    assert.equal(JSON.stringify(w.localStorage),storage);
    assert.equal(JSON.stringify(requests),JSON.stringify([
        {url:'/api/portability/heap-counter',options:{cache:'no-store'}}]));
    w.document.querySelector('#nsDraftClose').click();
    // First blocker is visible without inventing saved bytes.
    const blocked=structuredClone(evidence);
    blocked.state='blocked'; blocked.artifact=null;
    blocked.firstBlocker={operation:'save-plan',http:422,diagnostic:'Exact unsupported contract'};
    w.fetch=async()=>({ok:true,json:async()=>({ok:true,evidence:blocked})});
    await api.heapCounterReview();
    assert.match(w.document.body.textContent,/First exact blocker.*Exact unsupported contract/s);
    assert.match(w.document.body.textContent,/No saved artifact claimed/);
    w.fetch=async()=>({ok:false,json:async()=>({error:'Counter binary evidence integrity failed'})});
    await api.heapCounterReview();
    assert.match(w.document.body.textContent,/Counter evidence unavailable.*Nothing was changed/s);
    assert.equal(JSON.stringify(api.state),before);
    console.log('PASS heap Counter review: source, API, costs, unbound state, blocker, read-only drafts and GET');
    w.close();
})().catch(error=>{console.error(error);w.close();process.exitCode=1;});
