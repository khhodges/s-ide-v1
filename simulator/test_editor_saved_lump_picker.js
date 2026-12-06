'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {JSDOM} = require('jsdom');
(async () => {
 const dom = new JSDOM('<details id="editorSavedLumpPicker" open><select id="editorSavedLumpSort"><option value="name">A–Z</option><option value="compiled">Latest compile date</option></select><div id="editorSavedLumpChoices"></div><p id="editorSavedLumpError" hidden></p></details>', {runScripts:'outside-only'});
 const w=dom.window;
 const source=fs.readFileSync(__dirname+'/app-lumps.js','utf8');
 w.eval(source.slice(0,source.indexOf('\n}',source.indexOf('async function refreshEditorSavedLumps'))+2));
 const row=(version,extra={})=>({abstraction:'Example',token:'12345678',filename:'Example.lump',binary_hash:'a'.repeat(64),lump_version:version,...extra});
 w.fetch=async()=>({ok:true,json:async()=>[row(1),row(2),row(3,{archived:true})]});
 let selected;
 w.openLumpInEditor=async(token,options)=>{selected={token,options};};
 await w.refreshEditorSavedLumps();
 const list=w.document.getElementById('editorSavedLumpChoices');
 assert.equal(list.children.length,1);
 assert.match(list.textContent,/v2/);
 await list.firstChild.onclick();
 assert.equal(selected.options.exactSavedArtifact.lump_version,2);
 assert.equal(selected.options.exactSavedArtifact.abstraction,'Example');
 assert.equal(w.document.getElementById('editorSavedLumpPicker').open,false);
 w.openLumpInEditor=async()=>{throw Error('Draft retained');};
 await list.firstChild.onclick();
 assert.match(w.document.getElementById('editorSavedLumpError').textContent,/Draft retained/);
 assert(!list.firstChild.disabled);
 w.fetch=async()=>({ok:false,status:503});
 await w.refreshEditorSavedLumps();
 assert.match(w.document.getElementById('editorSavedLumpError').textContent,/503/);
 const rows=[
   row(1,{abstraction:'Zeta',compiled_at:1800000000}),
   row(1,{abstraction:'alpha',compiled_at:1700000000}),
   row(1,{abstraction:'heap.counter',compiled_at:1900000000}),
   row(1,{abstraction:'Beta',compiled_at:null}),
   row(1,{abstraction:'Tie',compiled_at:'2027-01-15T08:00:00Z'}),
   row(1,{abstraction:'Missing',compiled_at:'not-a-date'}),
 ];
 w.fetch=async()=>({ok:true,json:async()=>rows});
 await w.refreshEditorSavedLumps();
 assert.deepEqual([...list.children].map(b=>b.textContent.split(' · ')[0]),
   ['alpha','Beta','heap.counter','Missing','Tie','Zeta']);
 w.document.getElementById('editorSavedLumpSort').value='compiled';
 await w.refreshEditorSavedLumps();
 const names=[...list.children].map(b=>b.textContent.split(' · ')[0]);
 assert.equal(names[0],'heap.counter');
 assert.deepEqual(names.slice(-2),['Beta','Missing'],'undated entries last with deterministic name ordering');
 assert.match(list.firstChild.title,/Compiled: 2030/);
 rows.reverse();
 await w.refreshEditorSavedLumps();
 assert.deepEqual([...list.children].map(b=>b.textContent.split(' · ')[0]),names);
 dom.window.close();
 console.log('PASS saved-LUMP toolbar: latest choices, exact identity, guarded open, visible errors');
})().catch(e=>{console.error(e);process.exitCode=1;});
