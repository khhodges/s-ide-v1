'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const code = fs.readFileSync(__dirname + '/development-image-view.js', 'utf8');
function harness() {
    const listeners = {}, calls = [], status = {textContent:''};
    const frame = {contentWindow:{}, getAttribute:()=>'', setAttribute(){}, style:{}};
    const scope = {
        location:{hash:'#development-image?namespace=namespace:ascending', origin:'https://ide.test',
            pathname:'/simulator/',search:''},
        history:{replaceState(){}}, addEventListener:(name,fn)=>{listeners[name]=fn;},
        switchView(){}, stopSim(){calls.push('stop');},
        DesignSimulation:{stop(){calls.push('stop');},invalidate(){calls.push('invalidate');}},
        NamespaceDesignV1:{state:{document:{rows:[]}},async selectShared(key){calls.push(key);}},
        document:{getElementById:id=>id==='development-image'?{classList:{contains:()=>true}}:
            id==='developmentImageFrame'?frame:id==='developmentImageSimulationStatus'?status:null},
        fetch:async()=>({ok:true,json:async()=>({entries:[{id:'design:saved',selection_key:'namespace:phase1'}]})}),
        URL,URLSearchParams
    };
    scope.window=scope;
    vm.runInNewContext(code,scope);
    const choose=namespace=>listeners.message({origin:scope.location.origin,source:frame.contentWindow,
        data:{type:'development-image:selection',namespace}});
    return {scope,api:scope.DevelopmentImageView,calls,status,choose};
}
(async()=>{
    const h=harness();
    await h.api.selectForSimulation();
    assert.deepEqual(h.calls,['namespace:ascending']);
    h.choose('design:saved');
    assert(h.calls.includes('invalidate'),'changing inspected image revokes old simulation');
    await h.api.selectForSimulation();
    assert.equal(h.calls.at(-1),'namespace:phase1','catalog identity selects exact saved design');
    h.choose('historic');
    await assert.rejects(h.api.selectForSimulation(),/historical/);
    h.choose('namespace:legacy');
    await assert.rejects(h.api.selectForSimulation(),/legacy/);
    h.choose('namespace:ascending');
    let release;
    h.scope.NamespaceDesignV1.selectShared=()=>new Promise(resolve=>{release=resolve;});
    const pending=h.api.selectForSimulation();
    h.choose('namespace:phase1'); release(true);
    await assert.rejects(pending,/selection changed/);
    const stopped=h.api.selectForSimulation();
    h.api.stop(); release(true);
    await assert.rejects(stopped,/selection changed/);
    h.api.renderSimulation('NS[12] AliceMallory.Application: peer binding unavailable');
    assert.match(h.status.textContent,/NS\[12\]/,'precise blocker remains visible');
    const shell=fs.readFileSync(__dirname+'/app-shell.js','utf8');
    assert.match(shell,/_TOOLBAR_SIM_VIEWS = new Set\(\[[\s\S]*?'development-image'/);
    console.log('PASS Development Image exact selection, history rejection, selection/Stop races and visible errors');
})().catch(error=>{console.error(error);process.exitCode=1;});
