'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function harness(initialProfile, persisted) {
    const controls = {};
    const host = {
        innerHTML: '',
        querySelector: id => controls[id] ||= {},
        querySelectorAll: () => [],
    };
    const requests = [];
    const response = {
        ok: true, persisted, fingerprint: 'initial',
        document: {slotCount: 64, rows: [
            {slot: 1, name: 'Boot.NS', kind: 'namespace', sequence: 0},
            {slot: 2, name: 'Boot.Thread', kind: 'thread', sequence: 0},
            {slot: 9, name: 'Example', kind: 'lump', policy: 'Resident', sequence: 0},
        ]},
        projection: {rows: [], warnings: ['Unresolved binding warning']},
    };
    const scope = {
        document: {
            readyState: 'loading', addEventListener() {},
            getElementById: id => id === 'namespaceTable' ? host : null,
        },
        localStorage: {getItem: () => initialProfile, setItem() {}},
        NamespaceIdeNode: {savePending: async () => true},
        _nsRenderSavedVersionCell: () => '<td>NA</td>',
        fetch: async (url, options) => {
            if(url === '/api/namespace/design-copies')
                return {ok:true, json:async()=>({ok:true,copies:[]})};
            requests.push({url, method: options.method});
            if (scope.fail) return {ok: false, json: async () => ({error: 'Save refused'})};
            const data = structuredClone(response);
            if (url.includes('phase1')) data.persisted = persisted;
            else if (initialProfile === 'phase1') data.persisted = !persisted;
            if (options.method === 'PUT') {
                data.persisted = true;
                data.document = JSON.parse(options.body).document;
            }
            return {ok: true, json: async () => data};
        },
        updateNamespace: () => {
            const api = scope.NamespaceDesignV1;
            if (api.state.document) api.renderRows('<table><tbody>', host);
            else api.render();
        },
    };
    scope.window = scope;
    vm.runInNewContext(fs.readFileSync(__dirname + '/namespace-profile-names.js', 'utf8'), scope);
    vm.runInNewContext(fs.readFileSync(__dirname + '/namespace-design-v1.js', 'utf8'), scope);
    return {scope, api: scope.NamespaceDesignV1, host, controls, requests, response};
}

async function run() {
    const bootChoice = harness('ascending', true);
    await bootChoice.api.load();
    bootChoice.api.state.document.rows.push({slot:11,name:'ide.Amoeba',kind:'lump',policy:'Resident'});
    bootChoice.scope.updateNamespace();
    assert.match(bootChoice.host.innerHTML, /Set ide.Amoeba as boot target/);
    assert.match(bootChoice.host.innerHTML, /aria-pressed="false"/);
    assert.doesNotMatch(bootChoice.host.innerHTML, /Set Boot.Thread as boot target/);
    assert.equal((bootChoice.host.innerHTML.match(/⚡/g)||[]).length, 0, 'unselected rows show slot numbers, not bolts');
    bootChoice.api.boot(9);
    assert.equal((bootChoice.host.innerHTML.match(/⚡/g)||[]).length, 1, 'only the selected row has a bolt');
    bootChoice.api.boot(11);
    assert.deepEqual(Array.from(bootChoice.api.state.document.rows.filter(r=>r.boot), r=>r.slot), [11]);
    assert.match(bootChoice.host.innerHTML, /Current boot target: ide.Amoeba/);
    assert.equal((bootChoice.host.innerHTML.match(/⚡/g)||[]).length, 1, 'moving the target moves the single marker');
    assert.match(bootChoice.host.innerHTML, />9<\/button>/, 'previous target returns to its slot number');
    bootChoice.api.boot(2);
    assert.equal(bootChoice.api.state.document.rows.find(r=>r.slot===11).boot, true);
    bootChoice.api.state.saving=true;
    bootChoice.api.boot(9);
    assert.equal(bootChoice.api.state.document.rows.find(r=>r.slot===11).boot, true);
    bootChoice.api.state.saving=false;
    await bootChoice.api.save(false);
    assert.equal(bootChoice.api.state.dirty, false);
    assert.equal(bootChoice.api.state.document.rows.find(r=>r.slot===11).boot, true);
    console.log('PASS single lightning marker, numbered alternatives, guarded selection and design-only save');
    const copiesRoot = __dirname + '/../server/lumps/design-drafts/copies';
    if (fs.existsSync(copiesRoot)) {
        for (const directory of fs.readdirSync(copiesRoot)) {
            const file = copiesRoot + '/' + directory + '/design.json';
            if (!fs.existsSync(file)) continue;
            const source = fs.readFileSync(file, 'utf8');
            const saved = JSON.parse(source);
            const view = harness('ascending', true);
            await view.api.load();
            view.api.state.document = saved;
            view.scope.updateNamespace();
            const targets = saved.rows.filter(row => row.boot);
            assert.equal((view.host.innerHTML.match(/⚡/g)||[]).length, targets.length);
            for (const row of targets)
                assert(view.host.innerHTML.includes('Current boot target: ' + row.name));
            assert.equal(fs.readFileSync(file, 'utf8'), source, 'rendering never changes saved designs');
        }
        console.log('PASS saved Namespace markers match each design without modifying assignments');
    }
    for (const profile of ['ascending', 'phase1']) {
        const resizing = harness(profile, true);
        await resizing.api.load();
        assert.match(resizing.host.innerHTML, /NamespaceDesignV1.capacity\(this.value\)/);
        const rows = JSON.stringify(resizing.api.state.document.rows);
        for (const count of [16, 32, 80]) {
            resizing.api.capacity(count);
            assert.equal(resizing.api.state.document.slotCount, count);
            assert.equal(JSON.stringify(resizing.api.state.document.rows), rows);
            assert.match(resizing.host.innerHTML, new RegExp(`${count*4} table words / ${count*16} bytes`));
        }
        assert.equal(resizing.requests.length, 1, 'resizing must not save or bind');
        for (const bad of [15, 4097, 16.5, 'invalid']) {
            resizing.api.capacity(bad);
            assert.equal(resizing.api.state.document.slotCount, 80);
        }
        resizing.api.state.document.rows.push({slot:31, name:'Later', kind:'lump', policy:'Lazy'});
        resizing.api.capacity(16);
        assert.equal(resizing.api.state.document.slotCount, 80);
        assert.match(resizing.api.state.error, /including every occupied slot/);
        resizing.api.state.saving = true;
        resizing.api.capacity(32);
        assert.equal(resizing.api.state.document.slotCount, 80);
        resizing.api.state.saving = false;
        resizing.api.capacity(32);
        await resizing.api.save();
        assert.equal(resizing.api.state.document.slotCount, 32);
        assert.equal(resizing.api.state.dirty, false);
    }
    console.log('PASS editable table capacity in both profiles: sizing, occupied-slot protection, explicit save');
    if (process.argv.includes('--capacity-only')) return;
    const fresh=harness('ascending',true);
    await fresh.api.load();
    let stopped=0, invalidated=0;
    fresh.scope.DesignSimulation={stop(){stopped++;},invalidate(){invalidated++;}};
    fresh.response.fingerprint='updated';
    await fresh.api.reloadSaved();
    assert.equal(fresh.api.state.fingerprint,'updated');
    assert.equal(stopped,1);
    assert(invalidated>=1);
    assert.match(fresh.host.innerHTML,/Reload saved design/);
    fresh.api.policy(9,'Lazy');
    const draft=JSON.stringify(fresh.api.state.document), count=fresh.requests.length;
    await fresh.api.reloadSaved();
    assert.equal(fresh.requests.length,count,'dirty reload must not fetch or overwrite');
    assert.equal(JSON.stringify(fresh.api.state.document),draft);
    assert.match(fresh.api.state.error,/unsaved Namespace changes are retained/);
    const racing=harness('ascending',true);
    await racing.api.load();
    const originalFetch=racing.scope.fetch;
    racing.scope.fetch=async (...args)=>{
        const result=await originalFetch(...args);
        racing.api.policy(9,'Lazy');
        return result;
    };
    await racing.api.reloadSaved();
    assert.equal(racing.api.state.dirty,true);
    assert.equal(racing.api.state.document.rows[2].policy,'Lazy');
    assert.match(racing.api.state.error,/changed while reloading/);
    for (const profile of ['ascending', 'phase1']) {
        for (const persisted of [true, false, undefined]) {
            const {api, host, scope, controls, requests} = harness(profile, persisted);
            await api.load();
            assert.match(host.innerHTML, new RegExp(profile === 'phase1' ? 'Phase 1' : 'New layout'));
            assert.match(host.innerHTML, persisted === true ? /Saved design/ :
                persisted === false ? /Generated defaults — not saved/ : /Saved status unknown/);
            if (persisted === false) {
                assert.match(host.innerHTML, /No saved design file.*this environment/);
                assert.match(host.innerHTML, /not recovered user work/);
            }
            assert.deepEqual(requests.map(r => r.method), ['GET']);
            // An ordinary edit must supersede the saved label, while retaining origin.
            if (profile === 'phase1') api.capacity(80);
            else api.policy(9, 'Lazy');
            assert.match(host.innerHTML, /Unsaved local draft/);
            assert.match(host.innerHTML, /Local changes have not been saved/);
            assert.match(host.innerHTML, persisted === true ? /Loaded from a saved design/ :
                persisted === false ? /generated defaults, not recovered/ : /not confirmed saved/);
            assert.equal(requests.length, 1, 'editing must not save');
            scope.fail = true;
            await api.save();
            assert.match(host.innerHTML, /Unsaved local draft/);
            assert.match(controls['#nsSaveLayoutNote'].textContent, /Save refused/);
            scope.fail = false;
            await api.save();
            assert.equal(api.state.persisted, true);
            assert.equal(api.state.dirty, false);
            assert.match(host.innerHTML, /Saved design/);
            assert.doesNotMatch(host.innerHTML, /Unsaved local draft|Generated defaults/);
            // Ordinary save must not bind.
            assert.match(controls['#nsSaveLayoutNote'].textContent, /no GTs were bound/);
        }
    }
    const {api, host, requests} = harness('phase1', false);
    await api.load();
    api.capacity(80);
    api.setProfile('ascending');
    await new Promise(resolve => setImmediate(resolve));
    assert.match(host.innerHTML, /New layout.* · Saved design/);
    api.setProfile('phase1');
    assert.match(host.innerHTML, /Phase 1.* · Unsaved local draft/);
    assert.match(host.innerHTML, /generated defaults, not recovered/);
    assert.equal(api.state.document.slotCount, 80);
    api.setProfile('legacy');
    api.setProfile('phase1');
    assert.match(host.innerHTML, /Phase 1.* · Unsaved local draft/);
    assert.deepEqual(requests.map(r => r.method), ['GET', 'GET']);
    console.log('PASS Namespace profile, saved/generated evidence, dirty drafts, save results, and profile switching');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
