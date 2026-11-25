'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {JSDOM}=require('jsdom');

(async()=>{
    const dom=new JSDOM('<body></body>',{runScripts:'outside-only',url:'https://official.example/simulator/'});
    const w=dom.window;
    w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
    w.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new w.Event('close'));};
    let environment='development',imports=0,refreshes=0,fail=false;
    w.NamespaceDesignV1={state:{dirty:false,saving:false},refreshLibrary:async()=>{refreshes++;}};
    w.fetch=async(url,options)=>{
        const path=url.split('/').pop();
        if(path==='status')return {ok:true,json:async()=>({environment})};
        assert.equal(options.headers['X-Requested-With'],'NamespaceDesign');
        if(path==='preview')return {ok:true,json:async()=>({
            review:'frozen-review',namespaces:[{name:'Boot.Services'},{name:'Application'}],
            replacements:['design-drafts/copies/id/design.json'],changes:['new.lump'],
            binaries:2,unfinished:['Application NS[11] ide.Amoeba'],note:'No hardware changes',
        })};
        assert.equal(path,'import');
        imports++;
        const payload=JSON.parse(options.body);
        assert.equal(payload.review,'frozen-review');
        assert.equal(payload.confirm,true);
        assert.equal(payload.replaceDesigns,true);
        if(fail)return {ok:false,json:async()=>({error:'Durable save unavailable; do not repeat the edit'})};
        return {ok:true,json:async()=>({ok:true})};
    };
    w.eval(fs.readFileSync('simulator/library-promotion.js','utf8'));
    async function choose(){
        const input=w.document.querySelector('#libraryPromotionFile');
        Object.defineProperty(input,'files',{value:[{size:10,text:async()=>JSON.stringify({package:{},attestation:'signed'})}],configurable:true});
        await input.onchange();
    }
    await w.LibraryPromotion.open('a'.repeat(32));
    assert.match(w.document.querySelector('#libraryPromotionExport').href,/export\?design=aaaa/);
    await choose();
    assert.match(w.document.querySelector('#libraryPromotionReview').textContent,/ide.Amoeba/);
    w.document.querySelector('#libraryPromotionReplace').click();
    assert(w.document.querySelector('#libraryPromotionImport').disabled,'Development cannot import');
    assert.equal(imports,0,'Opening and reviewing never imports');
    environment='official';
    await w.LibraryPromotion.open('');
    assert(w.document.querySelector('#libraryPromotionExport').hidden);
    await choose();
    assert(w.document.querySelector('#libraryPromotionImport').disabled,'Replacements require explicit consent');
    w.document.querySelector('#libraryPromotionReplace').click();
    await w.document.querySelector('#libraryPromotionImport').onclick();
    assert.equal(imports,1);
    assert.equal(refreshes,1);
    assert.match(w.document.querySelector('#libraryPromotionMessage').textContent,/durably saved/);
    assert(w.document.querySelector('#libraryPromotionImport').disabled);
    await choose();
    w.document.querySelector('#libraryPromotionReplace').click();
    fail=true;
    await w.document.querySelector('#libraryPromotionImport').onclick();
    assert.match(w.document.querySelector('#libraryPromotionError').textContent,/do not repeat/);
    assert(w.document.querySelector('#libraryPromotionImport').disabled,'Failure requires a new review, not blind retry');
    dom.window.close();
    console.log('PASS promotion controls: export, review, unfinished evidence, development isolation, replacement consent, confirmed import and durable error');
})().catch(e=>{console.error(e);process.exitCode=1});
