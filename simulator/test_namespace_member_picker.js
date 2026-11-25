'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {JSDOM} = require('jsdom');

(async () => {
    const source = fs.readFileSync('simulator/namespace-design-v1.js', 'utf8');
    const dom = new JSDOM('<body></body>', {runScripts:'outside-only'});
    const w = dom.window;
    w.eval(`
        var root=window;
        var state={saving:false,profile:'ascending',document:{rows:[
            {slot:11,name:'ide.Amoeba',kind:'lump',policy:'Resident',boot:true}
        ]}};
        var sourceRequest=0;
        var slotCount=()=>64;
        var esc=s=>String(s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
        var changes=0;
        function changed(){changes++}
        function save(){throw Error('Test must not save')}
    `);
    w.eval(source.slice(source.indexOf('    function dialog('), source.indexOf('    function inspect(')));
    w.eval(source.slice(source.indexOf('    async function edit('), source.indexOf('    function showBindingFailure(')));
    w._nsLatestPlacementLumps = rows=>rows;
    w.fetch = async()=>({ok:true,json:async()=>[
        {abstraction:'ide.Amoeba',filename:'amoeba.lump',token:'exact',binary_hash:'abc',lump_version:7}
    ]});
    await w.edit(11);
    const menu=w.document.querySelector('#nsDraftLumpMenu');
    const summary=menu.querySelector('summary');
    assert(w.document.querySelector('#nsDraftLump').hidden);
    summary.click();
    assert(menu.open);
    const buttons=menu.querySelectorAll('button');
    assert.equal(buttons.length,2);
    buttons[1].click();
    assert(!menu.open);
    assert.match(summary.textContent,/ide.Amoeba.*amoeba.lump/);
    assert.equal(w.document.querySelector('#nsDraftName').value,'ide.Amoeba');
    assert.equal(w.document.querySelector('#nsDraftSlot').value,'11');
    assert.equal(w.document.querySelector('#nsDraftPolicy').value,'Resident');
    assert(w.document.querySelector('#nsDraftBoot').checked);
    assert.equal(w.eval('changes'),0,'Picking does not apply or save');
    assert(!w.eval('state.document.rows[0].selection'),'Saved selection unchanged');
    menu.open=true;
    menu.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
    assert(!menu.open);
    assert.equal(w.document.activeElement,summary);
    w.fetch=async()=>{throw Error('offline')};
    await w.edit(11);
    assert.match(w.document.querySelector('#nsDraftError').textContent,/offline/);
    assert.match(w.document.querySelector('#nsDraftLumpStatus').textContent,/reopen/);
    w.fetch=async()=>({ok:true,json:async()=>[]});
    await w.edit(11);
    assert.match(w.document.querySelector('#nsDraftLumpStatus').textContent,/No saved LUMPs/);
    dom.window.close();
    console.log('PASS Namespace member inline picker: open, choose, no save, Escape, error and empty states');
})().catch(error=>{console.error(error);process.exitCode=1});
