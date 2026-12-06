'use strict';
// Thread designer integration: source owns schemas; drafts own only placement.
(function(root) {
    let artifacts = [], selectedArtifactKey = null, message = '', busy = false, hooks;
    const artifactKey = a => a.filename + '|' + a.binary_hash;
    function selectArtifact(key) {
        selectedArtifactKey = artifacts.some(a=>artifactKey(a)===key) ? key : null;
    }
    const esc = s => String(s).replace(/[&<>"']/g, c =>
        ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const headers = () => Object.assign({'Content-Type':'application/json'},
        root.BuildApprovalView && root.BuildApprovalView._authHeaders ? root.BuildApprovalView._authHeaders() : {});
    async function json(url, body) {
        const r = await fetch(url,body === undefined ? {cache:'no-store'} :
            {method:'POST',headers:headers(),body:JSON.stringify(body)});
        const data = await r.json();
        if (!r.ok || data.ok === false) throw new Error(data.error || 'Tuple request failed');
        return data;
    }
    function runtimeTable(instances, callbacks) {
        let design, failure;
        try { design = callbacks.snapshot(); }
        catch (error) { failure = error.message; }
        return '<h4>Current simulator values — read-only</h4>' +
            '<p>Declared initial values are design intent, not observed values. ' +
            'Current values are sampled from a verified prepared simulator session when this panel refreshes. ' +
            'No initialization, execution, boot image, or hardware change. Reservations do not isolate instances; CR5 is shared within the Thread.</p>' +
            '<button type="button" onclick="TupleInstanceUI.inspect()">Refresh current values</button>' +
            (failure ? '<p>Unavailable: '+esc(failure)+'</p>' : '') +
            '<div style="overflow-x:auto"><table class="le-tu-table"><thead><tr>' +
            '<th>Originating Thread</th><th>Instance / tuple / field</th><th>Reserved Heap range</th>' +
            '<th>Declared initial value</th><th>Current simulator value</th></tr></thead><tbody>' +
            (instances || []).map(instance => {
                let observed = {available:false,reason:failure || 'Simulator unavailable.'};
                if (design && typeof sim !== 'undefined' && sim && root.TuplePreparation)
                    observed = root.TuplePreparation.lookup(sim,design,instance.name);
                return (instance.requirements || []).map(tuple => {
                    const name = instance.name+'.'+tuple.name;
                    const reservation = design && design.tuples.find(t => t.name === name);
                    const range = reservation ? reservation.offset+'..'+
                        (reservation.offset+tuple.fields.length-1) : 'Unavailable';
                    return tuple.fields.map(field => {
                        const qualified = name+'.'+field.name;
                        const value = observed.available && observed.fields.find(f => f.name === qualified);
                        return '<tr><td>'+esc(design ? design.target.namespaceName+' / '+
                            design.target.name+' (NS['+design.target.slot+'])' : 'Unavailable')+
                            '</td><td><code>'+esc(qualified)+'</code></td><td>'+esc(range)+
                            '</td><td>'+esc(field.initial)+'</td><td>'+
                            (value ? esc(value.current) : 'Unavailable — '+esc(observed.reason || 'Field not verified.'))+
                            '</td></tr>';
                    }).join('');
                }).join('');
            }).join('') + '</tbody></table></div>' +
            (!(instances || []).length ? '<p>No source-defined instances selected. Current values are unavailable.</p>' : '');
    }
    function inspect() {
        // Rendering performs only session validation and reads. It must not
        // share the reservation/preparation actions or their server requests.
        if (hooks) hooks.render();
    }
    function render(instances, callbacks) {
        hooks = callbacks;
        return '<section class="le-panel" id="le-tuple-instances"><h3>Source-defined tuple instances</h3>' +
            '<p>Reservations use abstraction dot-names, such as <code>ide.threads.Turn</code>. ' +
            'Source owns fields and initial values; this Thread layout owns offsets. CR5 remains shared within a Thread.</p>' +
            '<button type="button" onclick="TupleInstanceUI.refresh()">Refresh saved tuple programs</button> ' +
            '<label>Saved executable <select id="le-ti-artifact" onchange="TupleInstanceUI.selectArtifact(this.value)">' +
            '<option value=""'+(!selectedArtifactKey?' selected':'')+'>Select an exact saved executable</option>' +
            artifacts.map(a=>'<option value="'+esc(artifactKey(a))+'"'+
                (selectedArtifactKey===artifactKey(a)?' selected':'')+'>'+esc(a.owner)+' — '+
                esc(a.filename)+'</option>').join('')+'</select></label> ' +
            '<label>Abstraction-qualified instance <input id="le-ti-name" placeholder="Defaults to the declared abstraction"></label> ' +
            '<button type="button" onclick="TupleInstanceUI.reserve()"'+(busy?' disabled':'')+'>Review new reservation</button>' +
            '<p>Accepting a reservation edits this design draft only. Use <b>Save for next build</b> to approve it. ' +
            'Preparing below changes only the stopped simulator; it does not build or install a boot image.</p>' +
            '<ul>'+(instances || []).map(i=>'<li><code>'+esc(i.name)+'</code> — '+esc(i.filename)+
                ' <button type="button" data-instance="'+esc(i.name)+'" onclick="TupleInstanceUI.prepare(this.dataset.instance)">Review simulator preparation</button></li>').join('')+'</ul>' +
            '<p id="le-ti-status" role="status">'+esc(message)+'</p>'+
            runtimeTable(instances,callbacks)+'</section>';
    }
    async function action(fn) {
        if (busy) return;
        busy = true;
        const originalHooks = hooks;
        try { await fn(originalHooks); }
        catch (error) { message = error.message + ' No draft was replaced and no automatic repair was attempted.'; }
        finally { busy=false; originalHooks.render(); }
    }
    async function refresh() {
        return action(async () => { artifacts=(await json('/api/tuples/artifacts')).artifacts;
            if(!artifacts.some(a=>artifactKey(a)===selectedArtifactKey)) selectedArtifactKey=null;
            message=artifacts.length+' saved tuple programs available. No source was compiled or changed.'; });
    }
    async function reserve() {
        const key = document.getElementById('le-ti-artifact').value;
        const a = artifacts.find(a=>artifactKey(a)===key);
        const name = document.getElementById('le-ti-name').value.trim();
        return action(async h => {
            if (!a) throw new Error('Compile and save a source-defined tuple program, then refresh this list.');
            const before = h.snapshot();
            const result = await json('/api/tuples/reservation-plan',
                {design:before,filename:a.filename,binary_hash:a.binary_hash,name:name || a.owner});
            if(selectedArtifactKey!==key)
                throw new Error('Saved executable selection changed during lookup; review again.');
            if (JSON.stringify(h.snapshot()) !== JSON.stringify(before))
                throw new Error('Thread selection or draft changed during lookup; review again.');
            const proposal = result.design;
            const added = proposal.tuples.slice(before.tuples.length);
            if (!confirm('Reserve for '+before.target.name+':\n'+added.map(t=>
                t.name+' — heap '+t.offset+'..'+(t.offset+t.fields.length-1)+
                '; initial '+t.fields.map(f=>f.name+'='+f.initial).join(', ')).join('\n')+
                '\nDraft only. This does not initialize runtime words or approve the layout.')) return;
            if (!h.apply(proposal)) throw new Error('Browser storage failed; the original draft was retained.');
            message='Added '+added.map(t=>t.name).join(', ')+'. Runtime is uninitialized. Review and save the Thread design.';
        });
    }
    async function prepare(instance) {
        return action(async h => {
            if (typeof sim === 'undefined' || !sim) throw new Error('Simulator unavailable.');
            root.TuplePreparation.assertIdle(sim);
            const before = h.snapshot();
            const slot = root.TuplePreparation.existingSlot(sim,before.target,instance) ??
                root.TuplePreparation.freeSlot(sim);
            const data = await json('/api/tuples/prepare-plan',
                {target:before.target,design:before,instance,codeSlot:slot});
            if (JSON.stringify(h.snapshot()) !== JSON.stringify(before))
                throw new Error('Thread draft changed; review the selected approved layout again.');
            const plan = data.plan;
            const reviewed = root.TuplePreparation.review(sim,plan);
            if (!confirm('Prepare '+instance+' on '+plan.target.name+' only in the simulator?\n'+
                plan.ranges.map(r=>r.name+': heap '+r.offset+'..'+(r.offset+r.words-1)).join('\n')+
                '\n'+reviewed.changes.length+' new tuple words; private executable NS['+slot+'].\n'+
                'Existing prepared values will not be reset. No boot image or hardware change.')) return;
            const result = root.TuplePreparation.prepare(sim,reviewed);
            message=result.initialized ? 'Initialized '+result.reservedWords+' tuple words ('+
                result.changedWords+' changed) for '+instance+' on '+plan.target.name+
                '. Private executable NS['+slot+']; E GT 0x'+result.entryGT.toString(16)+
                '. Use an explicitly bound native caller; preparation does not run it.' :
                'Already prepared: no tuple values or executable words changed.';
            if (typeof updateUI === 'function') updateUI();
        });
    }
    root.TupleInstanceUI={render,refresh,selectArtifact,reserve,prepare,inspect};
})(globalThis);
