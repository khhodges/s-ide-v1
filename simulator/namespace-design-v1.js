/* The ascending profile of the Namespace editor. Drafts never write sim or ns-state. */
(function(root) {
    'use strict';
    const clone = value => JSON.parse(JSON.stringify(value));
    const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g,
        c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const hex = n => n == null ? 'Unresolved' : '0x' + n.toString(16).toUpperCase().padStart(8,'0');
    const state = {active:true, loading:false, saving:false, document:null, fingerprint:null,
        projection:null, persisted:null, error:'', dirty:false};
    const endpoint = '/api/namespace/design-v1';
    state.designId = '';
    let copies = [];
    let copiesLoaded = false;
    let copiesRequest = null;
    let loadRequest = null;
    function loadCopies() {
        if (copiesLoaded) return Promise.resolve();
        if (!copiesRequest) {
            copiesRequest = (async () => {
                const response = await fetch('/api/namespace/design-copies', {cache:'no-store'});
                const result = await response.json();
                if (!response.ok || !result.ok || !Array.isArray(result.copies))
                    throw Error(result.error || 'Saved Namespace list unavailable');
                copies = result.copies;
                copiesLoaded = true;
            })().finally(() => { copiesRequest = null; });
        }
        return copiesRequest;
    }
    const designQuery = () => state.designId ? '&design=' + encodeURIComponent(state.designId) : '';
    async function refreshLibrary() {
        if(state.dirty || state.saving) throw Error('Save the current draft before refreshing the library.');
        copiesLoaded=false;
        await loadCopies();
        syncNamespacePicker();
    }
    state.profile = 'ascending';
    const profileKey = 'church_namespace_design_profile';
    try {
        const saved = root.localStorage.getItem(profileKey);
        if (['ascending','phase1','legacy'].includes(saved)) {
            state.active = saved !== 'legacy';
            if (state.active) state.profile = saved;
        }
    } catch (_) { /* Storage may be unavailable; keep the default view usable. */ }
    // A shared link must name its profile; a bare #namespace otherwise depends
    // on this browser origin's remembered choice (or the ascending default).
    if(root.location && root.location.search) {
        const linkedProfile=new URLSearchParams(root.location.search).get('namespaceProfile');
        if(['ascending','phase1','legacy'].includes(linkedProfile)) {
            state.active=linkedProfile!=='legacy';
            if(state.active) state.profile=linkedProfile;
        }
    }
    const drafts = {};
    function selectionKey() {
        return 'namespace:' + (!state.active ? 'legacy' :
            state.designId ? 'copy:' + state.designId : state.profile);
    }
    function publishSelection() {
        root.NamespaceSelection?.select(selectionKey());
    }
    async function selectShared(key) {
        // An explicit link/selection must outlive the default startup fetch.
        // Do not silently discard it because the first profile is still loading.
        if (loadRequest) await loadRequest;
        if (key === selectionKey()) return true;
        if (state.loading || state.saving || state.dirty ||
                root._nsTableDirty || root._nsPrefetchDirty) {
            throw Error('Save the current Namespace before switching. Your draft is retained.');
        }
        if (!/^namespace:(legacy|ascending|phase1|copy:[^:]+)$/.test(key))
            throw Error('This is historical inspection, not an editable Namespace.');
        const value=key.slice(10);
        if (value.startsWith('copy:')) {
            await loadCopies();
            const item=copies.find(c=>c.id===value.slice(5));
            if (!item) throw Error('The selected Namespace is unavailable.');
            state.active=true;
            await selectCopy(item.id);
        } else {
            root.DesignSimulation?.stop();
            root.DesignSimulation?.invalidate();
            if(typeof root.stopSim==='function') root.stopSim();
            ++sourceRequest; invalidatePreview();
            state.active=value!=='legacy';
            state.designId=''; state.document=null;
            if(state.active) state.profile=value;
            try { root.localStorage.setItem(profileKey,value); } catch (_) {}
            if(state.active) await load();
            else root.updateNamespace();
        }
        if (state.error) throw Error(state.error);
        render();
        publishSelection();
        return true;
    }
    const slotCount = () => state.document.slotCount || 64;
    const metadata = () => [(0xf8800100 | (slotCount() << 10)) >>> 0, 0, state.document.rows.length - 1, 0];
    function paintBindingProgress() {
        // A network read can contain every event. Yield past a paint, rather
        // than updating and removing all intermediate DOM in one microtask.
        return new Promise(resolve => {
            const timer=setTimeout(resolve,100);
            if(typeof root.requestAnimationFrame==='function' && !document.hidden)
                root.requestAnimationFrame(()=>root.requestAnimationFrame(()=>{
                    clearTimeout(timer);resolve();
                }));
            else { clearTimeout(timer);setTimeout(resolve,0); }
        });
    }
    async function request(method, body) {
        const response = await fetch(endpoint + (state.profile === 'phase1' ? '?profile=phase1' :
            state.designId ? '?profile=ascending' : '') + designQuery(), {method, cache:'no-store',
            headers:{'Content-Type':'application/json','X-Requested-With':'NamespaceDesign',
                ...(body?.bind ? {'Accept':'application/x-ndjson'} : {})},
            ...(body ? {body:JSON.stringify(body)} : {})});
        if(response.ok && response.headers?.get('Content-Type')?.includes('application/x-ndjson')){
            const reader=response.body.getReader(), decoder=new TextDecoder();
            let buffer='', result;
            async function event(line){
                if(!line.trim()) return;
                const data=JSON.parse(line);
                if(data.type==='error') throw Error(data.message || data.error || 'Namespace binding failed');
                if(data.type==='result') result=data.result;
                else {
                    root.NamespaceBindingWindows?.progress(data);
                    if(data.type!=='waiting') await paintBindingProgress();
                }
            }
            try{
                while(true){
                    const chunk=await reader.read();
                    buffer+=decoder.decode(chunk.value,{stream:!chunk.done});
                    let end;
                    while((end=buffer.indexOf('\n'))>=0){await event(buffer.slice(0,end));buffer=buffer.slice(end+1);}
                    if(chunk.done) break;
                }
                if(buffer.trim()) await event(buffer);
                if(!result?.ok) throw Error('Binding connection ended before save confirmation. Reload the saved design before retrying.');
                return result;
            }finally{reader.releaseLock();}
        }
        const data = await response.json();
        if (!response.ok || !data.ok) throw Error(data.message || data.error || 'Namespace design request failed');
        return data;
    }
    function accept(data) {
        invalidatePreview();
        state.document = clone(data.document);
        state.inspection = data.inspection || null;
        state.fingerprint = data.fingerprint;
        state.projection = data.projection;
        state.composition = data.bindingReport?.composition || null;
        if (data.bindingReport && root.NamespaceBindingWindows?.setHeapMap) {
            root.NamespaceBindingWindows.setHeapMap(data.bindingReport);
        } else if (root.NamespaceBindingWindows?.setHeapMap) {
            const hasHeapRes = (state.document?.rows || []).some(r =>
                r && r.kind === 'thread' && Array.isArray(r.heapReservations) && r.heapReservations.length > 0);
            if (!hasHeapRes) {
                root.NamespaceBindingWindows.setHeapMap(null);
            } else {
                const expectedFp = state.fingerprint;
                request('GET', undefined, { bindingPreview: true }).then(preview => {
                    if (state.fingerprint === expectedFp && preview?.bindingReport) {
                        root.NamespaceBindingWindows.setHeapMap(preview.bindingReport);
                    }
                }).catch(() => {});
            }
        }
        state.persisted = typeof data.persisted === 'boolean' ? data.persisted : null;
        state.dirty = false;
        state.error = '';
        publishSelection();
    }
    function load() {
        if (loadRequest) return loadRequest;
        state.loading = true;
        loadRequest=(async()=>{
            try {
                await loadCopies();
                accept(await request('GET'));
            }
            catch (e) { state.error = e.message; }
            finally { state.loading = false; render(); }
        })().finally(()=>{loadRequest=null;});
        return loadRequest;
    }
    async function reloadSaved() {
        if (state.loading || state.saving) return;
        if (state.dirty) {
            state.error='Reload blocked: your unsaved Namespace changes are retained. Save them or duplicate this Namespace first.';
            render(); return;
        }
        const owner=JSON.stringify([state.profile,state.designId,state.document,state.fingerprint]);
        root.DesignSimulation?.stop();
        root.DesignSimulation?.invalidate();
        state.loading=true;
        try {
            const data=await request('GET');
            if (state.dirty || owner!==JSON.stringify([state.profile,state.designId,state.document,state.fingerprint]))
                throw Error('Namespace changed while reloading. Your local changes are retained; nothing was replaced.');
            ++sourceRequest;
            accept(data);
            const notice=document.getElementById('namespaceDesignDialog');
            if(notice?.dataset.bindingFailure==='true') notice.remove();
        } catch(error) { state.error=error.message; }
        finally { state.loading=false; render(); }
    }
    async function selectCopy(identifier) {
        // The initial default load can start while the catalog is awaited.
        if (loadRequest) await loadRequest;
        if (state.loading || state.saving) return;
        if (state.dirty) {
            state.error='Save your Namespace changes before switching copies. Your draft is retained.';
            render(); return;
        }
        const item = copies.find(c => c.id === identifier);
        if (identifier && !item) return;
        if(root.DesignSimulation) { root.DesignSimulation.stop(); root.DesignSimulation.invalidate(); }
        if(typeof root.stopSim==='function') root.stopSim();
        ++sourceRequest; invalidatePreview();
        state.designId=identifier;
        if (item) state.profile=item.profile;
        state.document=null;
        await load();
    }
    function duplicateNamespace() {
        if (state.loading || state.saving) return;
        if (state.inspection) {
            state.error='This diagnostic is an exact inspection, not an editable Namespace design. Nothing was duplicated.';
            render(); return;
        }
        if (state.dirty || !state.persisted) {
            state.error='Save the source Namespace before duplicating it. Your draft is retained.';
            render(); return;
        }
        if (document.getElementById('namespaceDuplicateDialog')) return;
        const dialog=document.createElement('dialog');
        dialog.id='namespaceDuplicateDialog';
        dialog.style.cssText='max-width:480px;background:#171723;color:#eee;border:1px solid #666;border-radius:8px;padding:20px';
        dialog.innerHTML=`<form><h3>Duplicate Namespace</h3>
            <p>Copy the saved layout and exact LUMP selections into an independent Namespace.
            The source is unchanged. Nothing is bound or activated; the new copy is not marked tested.</p>
            <label>New Namespace name <input name="name" required maxlength="128" autocomplete="off" style="width:100%;margin:10px 0"></label>
            <p role="alert" id="namespaceDuplicateError"></p>
            <button type="button" id="namespaceDuplicateCancel">Cancel</button>
            <button type="submit">Create copy</button></form>`;
        document.body.appendChild(dialog);
        dialog.addEventListener('cancel', event=>{ if(state.saving) event.preventDefault(); });
        dialog.addEventListener('close',()=>dialog.remove());
        dialog.querySelector('#namespaceDuplicateCancel').onclick=()=>{ if(!state.saving) dialog.close(); };
        dialog.querySelector('form').onsubmit=async event=>{
            event.preventDefault();
            const name=dialog.querySelector('input').value.trim();
            const errorBox=dialog.querySelector('#namespaceDuplicateError');
            if (!name || name.length>128 || /[\x00-\x1f]/.test(name)) {
                errorBox.textContent='Enter a Namespace name of 1–128 characters without control characters.';
                return;
            }
            if (name.toLowerCase()==='original' || copies.some(c=>c.name.toLowerCase()===name.toLowerCase())) {
                errorBox.textContent='That Namespace name is already in use. Choose a different name.';
                return;
            }
            errorBox.textContent='';
            const button=dialog.querySelector('[type=submit]');
            button.disabled=true; state.saving=true;
            try {
                const response=await fetch('/api/namespace/design-copies', {
                    method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'NamespaceDesign'},
                    body:JSON.stringify({profile:state.profile,sourceId:state.designId,
                        fingerprint:state.fingerprint,name})});
                const result=await response.json();
                if(!response.ok || !result.ok) throw Error(result.error || 'Namespace was not duplicated');
                copies.push(result.copy);
                dialog.close(); state.saving=false;
                await selectCopy(result.copy.id);
            } catch(error) {
                dialog.querySelector('#namespaceDuplicateError').textContent=error.message;
            } finally { state.saving=false; button.disabled=false; }
        };
        dialog.showModal(); dialog.querySelector('input').focus();
    }
    function setProfile(value) {
        if (state.dirty || root._nsTableDirty || root._nsPrefetchDirty) {
            root.alert('Save the current Namespace before switching. Your draft is retained.');
            render(); return;
        }
        invalidatePreview();
        if(root.DesignSimulation) root.DesignSimulation.stop();
        if(typeof root.stopSim==='function') root.stopSim();
        if (!['ascending','phase1','legacy'].includes(value)) return;
        if (state.loading || state.saving) {
            const select = document.getElementById('namespaceDesignProfile');
            if (select) select.value = state.active ? state.profile : 'legacy';
            return;
        }
        if(root.DesignSimulation) root.DesignSimulation.invalidate();
        ++sourceRequest;
        const placement = document.getElementById('namespaceDesignDialog');
        if (placement) placement.remove();
        drafts[state.profile] = {...state};
        state.active = value !== 'legacy';
        if (state.active && value !== state.profile) {
            Object.assign(state, drafts[value] || {document:null, fingerprint:null,
                projection:null, persisted:null, error:'', dirty:false, loading:false, saving:false,designId:''},
                {profile:value, active:true});
        }
        try { root.localStorage.setItem(profileKey, value); }
        catch (_) { /* Storage restrictions must not prevent loading the selected design. */ }
        if(root.location && root.location.search && root.history &&
                new URLSearchParams(root.location.search).has('namespaceProfile')) {
            const url=new URL(root.location.href);
            url.searchParams.set('namespaceProfile',value);
            root.history.replaceState(null,'',url.href);
        }
        const legacy = document.getElementById('bootCapacityPanel');
        if (legacy) legacy.hidden = state.active;
        root.updateNamespace();
        publishSelection();
    }
    function changed() {
        invalidatePreview();
        if(root.DesignSimulation) root.DesignSimulation.stop();
        ++sourceRequest; state.dirty=true; state.error=''; render();
    }
    function syncNamespacePicker() {
        const selector = document.getElementById('namespaceDesignProfile');
        if (selector) {
            const options='<option value="legacy">Original</option><option value="ascending">New Layout</option><option value="phase1">Phase 1</option>'+
                copies.map(c=>`<option value="copy:${esc(c.id)}">${esc(c.name)}</option>`).join('');
            // Periodic view refreshes must not destroy an open native menu.
            // Cache the authored markup (DOM serialization may escape it differently).
            if (selector._namespaceOptions !== options) {
                selector.innerHTML=options;
                selector._namespaceOptions=options;
            }
            const value=selectionKey().slice(10);
            if (selector.value !== value) selector.value=value;
            const disabled=state.loading || state.saving;
            if (selector.disabled !== disabled) selector.disabled=disabled;
            const menu=document.getElementById('namespacePickerMenu');
            const choices=document.getElementById('namespacePickerChoices');
            if (!menu || !choices) return;
            const name=document.getElementById('namespacePickerName');
            const selectedName=selector.selectedOptions[0]?.textContent || 'Choose Namespace';
            if (name.textContent !== selectedName) name.textContent=selectedName;
            if (choices._namespaceOptions !== options) {
                choices.innerHTML=Array.from(selector.options).map(option=>
                    `<button type="button" data-namespace-value="${esc(option.value)}">${esc(option.textContent)}</button>`).join('');
                choices._namespaceOptions=options;
            }
            choices.querySelectorAll('button').forEach(button=>{
                button.disabled=disabled;
                button.setAttribute('aria-pressed', String(button.dataset.namespaceValue===value));
            });
            if (!choices.onclick) choices.onclick=async event=>{
                const button=event.target.closest('button[data-namespace-value]');
                if (!button || !choices.contains(button) || button.disabled) return;
                const error=document.getElementById('namespacePickerError');
                error.hidden=true;
                try {
                    await root.NamespaceDesignV1.selectShared('namespace:'+button.dataset.namespaceValue);
                    syncNamespacePicker();
                    menu.open=false;
                    menu.querySelector('summary').focus();
                } catch (cause) {
                    error.textContent=cause.message || String(cause);
                    error.hidden=false;
                    syncNamespacePicker();
                }
            };
            if (!menu.onkeydown) menu.onkeydown=event=>{
                if(event.key==='Escape') {
                    event.preventDefault(); menu.open=false;
                    menu.querySelector('summary').focus();
                }
            };
        }
    }
    function render() {
        if (typeof root.updateThreadControl === 'function') root.updateThreadControl();
        if (typeof root._renderTraceExecutionIdentity === 'function') root._renderTraceExecutionIdentity();
        syncNamespacePicker();
        refreshHeader();
        if (!state.active) return;
        const host = document.getElementById('namespaceTable');
        if (!host) return;
        const capacity = document.getElementById('bootCapacityPanel');
        if (capacity) capacity.hidden = true;
        if (!state.document) {
            host.innerHTML = state.error ? `<p role="alert">${esc(state.error)}</p><button onclick="NamespaceDesignV1.load()">Retry</button>` :
                `<p>Loading ${esc(profileLabel())} Namespace design…</p>`;
            if (!state.loading && !state.error) load();
            return;
        }
        if (state.inspection) {
            const view=state.inspection;
            const address=value=>value==null?'Not allocated':hex(value);
            const lazy=view.rows.filter(row=>row.kind==='lump' && row.policy==='Lazy');
            const summary=view.candidateSummary;
            const summaryHtml=summary?`
                <section data-testid="fpga-candidate-summary" style="margin:12px 0;padding:12px;border:1px solid #444;border-radius:6px;background:rgba(20,24,36,0.65)">
                <h4 style="margin:0 0 8px;color:#e6c16d">FPGA Candidate Summary · ${esc(summary.boardProfile?.board||'')} (${esc(summary.boardProfile?.wireProtocol||'')})</h4>
                <p><strong>Residency &amp; Footprint:</strong> Envelope ${summary.footprint.envelopeBytes.toLocaleString()} B (128 KiB) · Primary live ${summary.footprint.primaryLiveBytes.toLocaleString()} B · Lazy reserved ${summary.footprint.primaryLazyReservedBytes.toLocaleString()} B · Primary headroom ${summary.footprint.primaryFreeHeadroomBytes.toLocaleString()} B · Capacity checks: <strong>${summary.footprint.capacityChecksPassed?'PASS':'FAIL'}</strong></p>
                <p><strong>Output Interface:</strong> ${esc(summary.outputInterface.peripheral)} (${esc(summary.outputInterface.uartTxHex)} / ${esc(summary.outputInterface.uartStatusHex)}) explicitly bound to <strong>${esc(summary.outputInterface.boundObserver.name)}</strong> (slot ${summary.outputInterface.boundObserver.slot}). ${esc(summary.outputInterface.displayDeviceAuthority)}.</p>
                <p><strong>Thread Heap / Scratch (${esc(summary.heapAllocations.threadName)}):</strong> ${summary.heapAllocations.reservedWords} / ${summary.heapAllocations.usableHeapWords} heap words reserved (${summary.heapAllocations.freeHeapWords} free; stack ${summary.heapAllocations.stackWords} words): ${summary.heapAllocations.reservations.map(r=>`${esc(r.name)} CR5[${r.baseOffset}..${r.endOffset}] (${r.words} w)`).join('; ')}.</p>
                <details open><summary>Exact Artifact Selections (Portable vs Localized Derivatives)</summary>
                <table class="ns-table"><thead><tr><th>Artifact</th><th>Slot</th><th>Policy</th><th>Saved File / Rev</th><th>Portable SHA-256</th><th>Localized SHA-256</th><th>Device Authority</th></tr></thead><tbody>
                ${summary.artifactSelections.map(a=>`<tr><td>${esc(a.name)}</td><td>${a.slot}</td><td>${esc(a.policy)}</td><td>${esc(a.savedFilename)} · v${a.savedRevision}</td><td><code>${esc(a.portableBinarySha256.slice(0,16))}…</code></td><td><code>${esc((a.lazyPayloadSha256||a.localizedDerivativeSha256).slice(0,16))}…</code></td><td>${esc(a.deviceAuthority)}</td></tr>`).join('')}
                </tbody></table></details>
                <details><summary>Bounded Physical-Run Checklist (Not Executed)</summary>
                <ol>${summary.physicalRunChecklist.map(step=>`<li>${esc(step)}</li>`).join('')}</ol>
                <p>${esc(summary.evidenceBoundary)}</p></details>
                </section>`:'';
            host.innerHTML=`<h3>${esc(view.name)}</h3>
                <p role="status">Read-only diagnostic Namespace · original image, not live RAM.</p>
                <p>${view.name==='NamespaceOne'?'Active diagnostic region':summary?'Prepared Genesis V2 calculator candidate':'Inactive peer region'} ·
                Namespace base ${address(view.metadata.namespaceBaseByte)} · 64 KiB</p>
                <p role="status" data-testid="ns-lazy-summary">${lazy.length ? `Lazy-load LUMPs: ${lazy.map(row=>`${esc(row.name)} · ${row.sizeBytes} bytes · byte address ${address(row.byteAddress)}`).join('; ')}. Reviewed payload available; absent in original image. Live installation is not confirmed by this snapshot.` : 'No Lazy-load LUMPs assigned in this Namespace.'}</p>
                ${summaryHtml}
                <div style="overflow-x:auto"><table class="ns-table"><thead><tr>
                <th>Idx</th><th class="ns-saved-version-col">v#</th><th class="ns-label-col">Label</th>
                <th>W0: Location</th><th>W1: Type</th><th>W1: F</th><th>W1: G</th><th>W1: Limit</th>
                <th>W1: Seq</th><th>W2: Integrity32</th><th>Source</th></tr></thead><tbody>
                ${view.rows.map(row=>{
                    const symbolic=row.kind==='namespace-reference';
                    const authority=row.rawWords[1] >>> 0;
                    return `<tr id="ns-row-${row.slot}" class="ns-row" data-ns-slot="${row.slot}" data-load-policy="${esc(row.policy)}"${row.policy==='Lazy'?' style="color:#f0a040;background:rgba(240,160,64,0.06)"':''}>
                    <td class="ns-idx-cell">${row.slot}${row.boot?' <span class="boot-entry-active" title="Boot entry in the original image">boot</span>':''}</td>
                    <td class="ns-saved-version-cell ns-saved-version-unavailable" title="No saved revision number in this diagnostic snapshot">NA</td>
                    <td class="ns-label ns-label-clickable"><button class="ns-source-link" type="button" style="background:none;border:0;padding:3px 0;color:#f0ca57;font:inherit;text-decoration:underline;cursor:pointer" onclick="NamespaceDesignV1.source(${row.slot})"
                        title="${row.kind==='lump'?'Open exact diagnostic code in editor':'Inspect exact object definition'}">${esc(row.name)}</button></td>
                    <td title="Exact original descriptor location; word address for RAM, device address for MMIO. Byte address: ${address(row.byteAddress)}">${symbolic?'Not allocated':hex(row.location)}</td>
                    <td title="Namespace descriptors do not record a GT type. Object kind: ${esc(row.kind)}">—</td>
                    <td class="ns-flag">${symbolic?'—':authority>>>31}</td>
                    <td class="ns-flag">${symbolic?'—':(authority>>>30)&1}</td>
                    <td title="Descriptor span: ${row.sizeBytes==null?'not allocated':row.sizeBytes+' bytes'}">${row.limit==null?'—':'0x'+row.limit.toString(16).toUpperCase().padStart(5,'0')}</td>
                    <td>${symbolic?'—':row.sequence}</td>
                    <td>${symbolic?'—':hex(row.rawWords[2])}</td>
                    <td class="ns-entry-actions"><span class="ns-fixed-policy" data-testid="ns-load-policy" style="color:${row.policy==='Lazy'?'#f0a040':'#4ec9b0'}">${esc(row.policy==='Lazy'?'Lazy-load':row.policy)}${row.kind==='lump'?` · ${row.sizeBytes} bytes`:''}</span>
                    <small style="display:block;white-space:normal;max-width:24rem;color:#aaa">${esc(row.residency)}</small>
                    ${row.kind==='lump'?`<button type="button" onclick="NamespaceDesignV1.portability(${row.slot})">Compare LUMP bytes</button>`:''}</td></tr>`;
                }).join('')}</tbody></table></div>
                ${view.warnings.map(w=>`<p>${esc(w)}</p>`).join('')}
                <details><summary>Exact image identity and Namespace header</summary>
                <p>Image SHA-256: <code>${esc(view.imageSha256)}</code></p>
                <pre>${esc(JSON.stringify(view.metadata,null,2))}</pre></details>`;
            return;
        }
        // The original table owns its toolbar, statistics, columns and styles.
        // Supply design rows without projecting them into the live simulator.
        root.updateNamespace(true);
    }
    function prepareLoad(action = 'prepare') {
        if (state.loading || state.saving) {
            root.alert('Wait for the Namespace operation to finish. Nothing was sent.');
            return;
        }
        if (state.active && (state.dirty || state.persisted !== true || !state.fingerprint)) {
            root.alert('Bind Namespace Design to save your changes first, then Prepare the application image. Nothing was changed or sent.');
            return;
        }
        if (!state.active && (root._nsTableDirty || root._nsPrefetchDirty)) {
            root.alert('Save the Namespace Table first, then Prepare the application image. Nothing was changed or sent.');
            return;
        }
        const query = new URLSearchParams({profile: state.active ? state.profile : 'legacy'});
        if (state.active) {
            query.set('fingerprint', state.fingerprint);
            if (state.designId) query.set('design', state.designId);
        }
        // The server resolves and checks the exact saved design; the IDE then
        // shows Development Image as its own view inside this shell.
        if (root.DevelopmentImageView) root.DevelopmentImageView.openFromNamespace(query.toString(), action);
        else root.location.href = '/api/development-image/open?' + query.toString();
    }
    function snapshot() {
        const rows=state.document.rows;
        return {counts:{max:slotCount(),assigned:rows.length,resident:rows.filter(r=>r.policy!=='Lazy').length,
            lazy:rows.filter(r=>r.policy==='Lazy').length,garbage:0,free:slotCount()-1-rows.length}};
    }
    function profileLabel() {
        const item=copies.find(c=>c.id===state.designId);
        return item ? item.name : root.NamespaceProfileNames.label(state.profile);
    }
    function designStatus() {
        if (state.inspection) return `<div class="nr-state" role="status">
            <span class="nr-saved">Exact diagnostic inspection</span>
            <span class="nr-state-note">Read-only · not live RAM · no hardware changes</span></div>`;
        const icon = typeof root._namespaceHeaderIcon === 'function' ? root._namespaceHeaderIcon : () => '';
        const origin = state.persisted === true
            ? 'Loaded from a saved design in this environment.'
            : state.persisted === false
                ? 'No saved design file was found for this profile in this environment. These are generated defaults, not recovered user work.'
                : 'Saved-state evidence is unavailable; this design is not confirmed saved.';
        const label = state.loading ? 'Loading design…' : state.saving ? (state.bindingNow?'Binding…':'Saving…') : state.dirty ? 'Unsaved local draft'
            : state.persisted === true ? 'Saved design'
            : state.persisted === false ? 'Generated defaults — not saved' : 'Saved status unknown';
        const status = state.loading || state.saving || state.persisted !== true ? 'unknown' : state.dirty ? 'draft' : 'saved';
        const note = state.designId ? ''
            : profileLabel().replace(/^[^—]*—\s*/, '');
        return `<div id="namespaceDesignStatus" class="nr-state" role="status"
                aria-label="${esc(profileLabel())} · ${label}"
                title="${esc(origin)}${state.dirty?' Local changes have not been saved.':''}${state.dirty || state.persisted === false?' Save explicitly; binding remains a separate action.':''}">
            <span class="nr-saved" data-status="${status}">${status==='saved'?icon('check'):''}${label}</span>
            ${note ? `<span class="nr-state-note">${esc(note)}</span>` : ''}
            </div><div class="nr-file-actions" role="group" aria-label="Saved design actions">
            <button type="button" id="reloadNamespaceSaved" onclick="NamespaceDesignV1.reloadSaved()" ${state.loading || state.saving?'disabled':''}>${icon('reload')}Reload saved design</button>
            <button type="button" id="duplicateNamespace" onclick="NamespaceDesignV1.duplicateNamespace()" ${state.loading || state.saving?'disabled':''}>${icon('copy')}Duplicate Namespace</button>
            <button type="button" id="namespaceLibraryPromotion" onclick="LibraryPromotion.open(NamespaceDesignV1.state.designId)" ${state.loading || state.saving || state.dirty?'disabled':''}>Promote saved designs</button></div>`;
    }
    function refreshHeader() {
        const host = document.getElementById('namespaceHeaderStatus');
        if (!host) return;
        if (state.active) {
            host.innerHTML = designStatus();
        } else {
            const ready = root._nsState && Array.isArray(root._nsState.abstractions) && !root._nsStateError;
            const dirty = root._nsTableDirty || root._nsPrefetchDirty;
            host.innerHTML = `<div class="nr-state" role="status"><span class="nr-saved" data-status="${dirty?'draft':'unknown'}">${dirty?'Unsaved local draft':ready?'Saved assignments':'Saved status unavailable'}</span><span class="nr-state-note">Original Namespace table</span></div>`;
        }
        const evidenceButton=document.createElement('button');
        evidenceButton.type='button';
        evidenceButton.id='heapCounterReview';
        evidenceButton.textContent='Review historical Counter v1';
        evidenceButton.onclick=heapCounterReview;
        host.appendChild(evidenceButton);
    }
    function renderRows(html, host) {
        const d=state.document, p=state.projection;
        // Keep the original 11-column table and its compact controls.
        html+=`<tr id="ns-row-0" class="ns-row"><td class="ns-idx-cell">0</td><td class="ns-saved-version-col">—</td><td class="ns-label ns-label-clickable" onclick="NamespaceDesignV1.inspect(0)">Namespace header</td><td>${hex(metadata()[0])}</td><td colspan="5">W1 base ${hex(0)} · W2 members ${d.rows.length-1} · W3 ${hex(0)}</td><td>—</td><td><button class="btn btn-xs ns-inspect-btn" onclick="NamespaceDesignV1.inspect(0)">Inspect</button></td></tr>`;
        const displayCount=Math.min(slotCount(),Math.max(...d.rows.map(row=>row.slot))+1);
        for(let slot=1;slot<displayCount;slot++) {
            const r=d.rows.find(r=>r.slot===slot);
            if(!r) {
                html+=`<tr id="ns-row-${slot}" class="ns-row" style="opacity:0.45"><td class="ns-idx-cell">${slot}</td><td class="ns-saved-version-cell ns-saved-version-unavailable">NA</td><td colspan="8" style="color:#555;font-style:italic;font-size:0.8rem">(no entry installed)</td><td class="ns-entry-actions"></td></tr>`;
                continue;
            }
            const projection=p.rows.find(v=>v.slot===slot);
            const boundPeer = !state.dirty && r.peer && state.composition?.namespaces.find(n =>
                n.identity.designId === r.peer.designId && n.identity.profile === r.peer.profile);
            const current=!state.dirty && projection && projection.policy===r.policy && projection.name===r.name;
            const location=boundPeer?boundPeer.baseWord:r.kind==='namespace'?0:r.kind==='mmio'?r.address:current?projection.location:null;
            const limit=boundPeer?boundPeer.tableWords-1:r.kind==='namespace'?slotCount()*4-1:r.kind==='mmio'?r.limit:current?projection.limit:null;
            const select=r.kind==='lump'?`<select aria-label="Load policy for slot ${slot}" onchange="NamespaceDesignV1.policy(${slot},this.value)" style="margin-left:5px;background:#0d0d1a;color:#d0d0e8;border:1px solid #6b5320;border-radius:3px;font-size:0.68rem;padding:1px 3px;"><option ${r.policy==='Resident'?'selected':''}>Resident</option><option ${r.policy==='Lazy'?'selected':''}>Lazy</option></select>`:
                `<span class="ns-fixed-policy">${r.kind==='mmio'?'Resident I/O register':r.kind==='thread'?'Resident · Thread':r.kind==='namespace-reference'?'Resident · Peer reference':'Bootstrap'}</span>`;
            const clear=['lump','namespace-reference'].includes(r.kind)&&!r.boot?`<button class="btn btn-xs" onclick="NamespaceDesignV1.clear(${slot})" style="background:#2e1a1a;color:#f87171;border:1px solid rgba(248,113,113,0.35);margin-right:4px;font-size:0.65rem;padding:1px 5px;">Clear</button>`:'';
            const selection=r.selection||{};
            const versionCell=root._nsRenderSavedVersionCell({slot,name:r.name,
                lump_version:selection.revision,filename:selection.filename,
                token:selection.token,binary_hash:selection.binaryHash},null,slot);
            html+=`<tr id="ns-row-${slot}" class="ns-row" data-ns-slot="${slot}">
            <td class="ns-idx-cell" style="white-space:nowrap">${clear}${r.kind==='lump'?`<button type="button" class="ns-boot-btn${r.boot?' boot-entry-active':''}" style="border:0;${r.boot?'':'background:transparent;'}" aria-label="${esc(r.boot?'Current boot target: '+r.name:'Set '+r.name+' as boot target')}" aria-pressed="${!!r.boot}" title="${esc(r.boot?'Current lightning-bolt entry · slot '+slot:'Set '+r.name+' as lightning-bolt entry (save design to keep)')}" onclick="event.stopPropagation();NamespaceDesignV1.boot(${slot})" ${state.saving?'disabled':''}>${r.boot?'⚡':slot}</button>`:`<span>${slot}</span>`}</td>
            ${versionCell}
            <td class="ns-label ns-label-clickable" style="cursor:pointer;text-decoration:underline dotted" onclick="NamespaceDesignV1.source(${slot})">${esc(r.name)}</td>
            <td style="cursor:pointer;text-decoration:underline dotted;color:#4ec9b0" onclick="NamespaceDesignV1.inspect(${slot})">${hex(location)}</td>
            <td>Inform</td><td class="ns-flag">0</td><td class="ns-flag">0</td><td>${limit==null?'Unallocated':'0x'+limit.toString(16).toUpperCase().padStart(5,'0')}</td><td>${r.sequence}</td>
            <td title="Private binding only; not installed">${boundPeer?'Bound snapshot':'Unbound'}</td>
            <td class="ns-entry-actions"><button class="btn btn-xs ns-inspect-btn" onclick="NamespaceDesignV1.inspect(${slot})">Inspect and resolve</button>${r.kind==='lump'?`<button class="btn btn-xs" style="background:#2d4a3e;color:#4ec9b0;border:1px solid rgba(78,201,176,0.35)" onclick="NamespaceDesignV1.assigned(${slot})">Open assigned LUMP</button>`:''}${select}${r.kind==='lump'?`<button class="btn btn-xs ns-identity-btn" style="background:#27233b;color:#c4a7ff;border:1px solid rgba(196,167,255,0.35);margin-left:5px;font-size:0.65rem;padding:1px 5px" onclick="NamespaceDesignV1.identity(${slot})">Identity</button>`:''}</td></tr>`;
        }
        html+='</tbody></table><p id="nsSaveLayoutNote" role="status"></p>';
        html+=`<button class="btn" onclick="NamespaceDesignV1.peerReference()" ${state.loading||state.saving?'disabled':''}>Add peer Namespace reference</button>`;
        html+=` <button class="btn" onclick="NamespaceDesignV1.save(false)" ${state.loading||state.saving?'disabled':''}>Save design only</button>`;
        if(state.document.rows.some(r=>r.kind==='namespace-reference'))
            html+='<p>Bind freezes both Namespace revisions together. Prepare uses that exact pair; changing either design requires Bind again. Save design only does not bind or activate.</p>';
        if(state.composition && !state.dirty)
            html+=`<p role="status">Bound pair · ${state.composition.capacityWords} words · not installed</p>`+
                state.composition.namespaces.map(n=>`<p>${esc(n.identity.profile)} / ${esc(n.identity.designId||'Original')} · revision ${esc(n.fingerprint)} · base word ${hex(n.baseWord)}</p>`).join('');
        html+=`<p>Slot 0 metadata · 1 Namespace self · 2 entry Thread. Other entries are customized for this Namespace.</p><label>Total slots (including metadata) <input type="number" min="16" max="4096" step="1" value="${slotCount()}" onchange="NamespaceDesignV1.capacity(this.value)" ${state.saving?'disabled':''}></label><p>${slotCount()*4} table words / ${slotCount()*16} bytes · CR15 table-only limit ${slotCount()*4-1}. Resizing is an unsaved design edit; it does not bind or activate an image.</p>`;
        host.innerHTML=(document.getElementById('namespaceHeaderStatus')?'':designStatus())+html;
        refreshHeader();
        const saveButton=host.querySelector('#nsSaveBtn');
        const legacyBind=host.querySelector('#nsBindPlacementsBtn');
        if(legacyBind) legacyBind.hidden=true;
        saveButton.onclick=()=>save(true);
        saveButton.textContent=state.saving?(state.bindingNow?'Binding…':'Saving…'):'Bind Namespace Design';
        saveButton.title='Save this design and show fresh C-list binding results. Does not activate or change a running image.';
        saveButton.disabled=state.saving;
        let inspectButton=host.querySelector('#nsInspectBindingsBtn');
        if(!inspectButton && typeof saveButton.after==='function'){
            inspectButton=document.createElement('button');
            inspectButton.id='nsInspectBindingsBtn';
            inspectButton.type='button';
            inspectButton.className='btn';
            inspectButton.textContent='Inspect saved bindings';
            inspectButton.title='Read saved C-list, method and CR5 heap binding evidence without binding or changing the design.';
            saveButton.after(inspectButton);
        }
        if(inspectButton){
            inspectButton.onclick=inspectSavedBindings;
            inspectButton.disabled=state.saving || state.loading;
        }
        if(state.dirty) saveButton.textContent+=' *';
        if(typeof root._namespaceHeaderIcon === 'function' && typeof saveButton.insertAdjacentHTML === 'function')
            saveButton.insertAdjacentHTML('beforeend',root._namespaceHeaderIcon('arrow'));
        host.querySelector('#nsSaveLayoutNote').textContent=state.saving?'Saving selected Namespace…':state.error ||
            profileLabel()+' · API-only allocations · design only, not installed. '+(state.dirty?'Unsaved changes. ':'')+
            p.warnings.join('; ');
        const bolt=host.querySelector('#nsBoltDrag');
        bolt.ondragstart=e=>e.dataTransfer.setData('text/plain','ascending-boot');
        host.querySelectorAll('[data-ns-slot]').forEach(row=>{
            row.ondragover=e=>e.preventDefault();
            row.ondrop=e=>{e.preventDefault();if(e.dataTransfer.getData('text/plain')==='ascending-boot')boot(Number(row.dataset.nsSlot));};
        });
    }
    function policy(slot,value) {
        if(state.saving) return;
        const row=state.document.rows.find(r=>r.slot===slot);
        if(row && row.kind==='lump' && ['Lazy','Resident'].includes(value)) {row.policy=value;changed();}
    }
    async function addFromOriginal() {
        if(state.saving) return;
        const name=document.getElementById('_nsPlacementName').value.trim();
        const slotText=document.getElementById('_nsPlacementSlot').value;
        const slot=slotText?Number(slotText):Array.from({length:slotCount()-3},(_,i)=>i+3).find(i=>!state.document.rows.some(r=>r.slot===i));
        const error=document.getElementById('_nsAddError');
        if(!name || name.length>128 || /[\x00-\x1f\x7f]/.test(name) || !Number.isInteger(slot) || slot<3 || slot>=slotCount() || state.document.rows.some(r=>r.slot===slot||r.name===name)) {
            error.textContent=`Choose a unique name and a free slot from 3 to ${slotCount()-1}.`;return;
        }
        const picker=document.getElementById('_nsAddSelect');
        const record=picker && (root._nsAddAvailableList||[])[picker.selectedIndex-1];
        const row={slot,name,kind:'lump',policy:state.profile==='phase1'?'Resident':'Lazy',sequence:0};
        if(record) row.selection={token:record.token,filename:record.filename,
            binaryHash:record.binary_hash,revision:record.lump_version};
        state.document.rows.push(row);changed();
        document.getElementById('_nsAddModalOverlay').remove();
        await save();
    }
    function boot(slot) {
        if(state.saving) return;
        const row=state.document.rows.find(r=>r.slot===slot);
        if(!row || row.kind!=='lump') return;
        state.document.rows.forEach(r=>{r.boot=r===row;});changed();
    }
    async function showInformation(application = false) {
        const modal = document.getElementById('namespaceInfoDialog');
        const content = document.getElementById('namespaceInfoContent');
        if (modal.open) return;
        const guides = {
            'Cooperative Retry — USER B — Review': 'namespace-application-cooperative-user-b.md',
            'Cooperative Retry — All Waiting — Review': 'namespace-application-cooperative-all-waiting.md'
        };
        const selector = document.getElementById('namespaceDesignProfile');
        const selectedName = selector?.selectedOptions?.[0]?.textContent || 'Selected Namespace';
        const filename = application ? guides[selectedName] : 'namespace-as-an-application.md';
        const link = document.getElementById('namespaceInfoDocument');
        document.getElementById('namespaceInfoTitle').textContent = application
            ? selectedName : 'The Namespace as an application';
        link.hidden = !filename;
        if (filename) link.href = '/docs/' + filename;
        else link.removeAttribute('href');
        modal.dataset.trigger = application ? 'namespaceApplicationInfoButton' : 'namespaceInfoButton';
        const requestId = modal.dataset.request = String(Number(modal.dataset.request || 0) + 1);
        content.textContent = 'Loading Namespace information…';
        // Native modal focus and Escape behavior belong to this dialog,
        // not to the editor or simulator's document-level shortcuts.
        if (!modal.dataset.keyboardBound) {
            modal.addEventListener('keydown', event => event.stopPropagation());
            modal.addEventListener('close', () => {
                const trigger = document.getElementById(modal.dataset.trigger);
                if (trigger) trigger.focus({preventScroll:true});
            });
            modal.dataset.keyboardBound = 'true';
        }
        modal.showModal();
        modal.scrollTop = 0;
        if (!filename) {
            content.textContent = 'An application guide has not been written for ' + selectedName +
                '. Guides are currently available for Cooperative Retry — USER B — Review and Cooperative Retry — All Waiting — Review. No design data was changed.';
            return;
        }
        try {
            const response = await fetch('/docs/' + filename, {cache:'no-cache'});
            if (!response.ok) throw Error(`Document request failed (HTTP ${response.status}).`);
            const markdown = await response.text();
            if (modal.dataset.request !== requestId || !modal.open) return;
            content.innerHTML = root.renderMarkdown(markdown);
        } catch (error) {
            if (modal.dataset.request !== requestId || !modal.open) return;
            content.textContent = 'Could not load Namespace information. ' + error.message +
                ' No design data was changed. Close and reopen this popup to retry, or use the Markdown document link below.';
        }
    }
    function identity(slot) {
        root._nsShowIdentity(slot,state.document.rows.find(r=>r.slot===slot));
    }
    function dialog(title, content) {
        const old=document.getElementById('namespaceDesignDialog');
        if(old) old.remove();
        const overlay=document.createElement('div');
        overlay.id='namespaceDesignDialog';
        overlay.style.cssText='position:fixed;inset:0;background:#000b;z-index:10001;display:flex;align-items:center;justify-content:center;padding:20px';
        overlay.innerHTML=`<section role="dialog" aria-modal="true" aria-label="${esc(title)}" style="background:#12121f;color:#ddd;padding:24px;max-width:620px;width:100%;max-height:85vh;overflow:auto;border:1px solid #777;border-radius:6px"><h3>${esc(title)}</h3>${content}<button class="btn" id="nsDraftClose">Close</button></section>`;
        document.body.appendChild(overlay);
        overlay.querySelector('#nsDraftClose').onclick=()=>overlay.remove();
        return overlay;
    }
    async function heapCounterReview() {
        const overlay=dialog('heap.counter · portable packaging review',
            '<p role="status">Loading retained packaging evidence…</p>');
        const section=overlay.querySelector('section');
        section.style.maxWidth='1000px';
        const content=document.createElement('div');
        section.insertBefore(content,overlay.querySelector('#nsDraftClose'));
        section.querySelector('[role=status]').remove();
        try {
            const response=await fetch('/api/portability/heap-counter',{cache:'no-store'});
            const data=await response.json();
            if(!response.ok || !data.ok) throw Error(data.error || 'Retained evidence unavailable');
            if(!overlay.isConnected) return;
            const r=data.evidence, a=r.artifact, c=r.contract;
            content.innerHTML=`<section data-testid="heap-counter-review">
                <p><strong>Historical v1 evidence, not the current Counter.</strong> The current saved Counter has no helper dependency. Open heap.counter through Open saved LUMP for the current source.</p>
                <p role="status"><strong>Packaging: ${esc(r.state)}. Dependencies: unbound. Execution: ${esc(r.execution.state)}.</strong></p>
                <p>Read-only retained evidence · not a new compile or save · no live selection, binding, RAM initialization or hardware change.</p>
                ${r.firstBlocker?`<h4>First exact blocker</h4><pre style="white-space:pre-wrap">${esc(JSON.stringify(r.firstBlocker,null,2))}</pre>`:''}
                <h4>Heap state and ownership</h4>
                <p>${esc(c.context)}</p><p>${esc(c.trust)}</p><p>${esc(c.lifetime)}</p>
                <pre style="white-space:pre-wrap">${esc(JSON.stringify({heap:c.heap,api:c.api,helper:c.helper},null,2))}</pre>
                <p>${esc(c.limits)} No purity, same-Thread adversarial isolation, physical portability or Lazy execution claim.</p>
                <details open><summary>Historical v1 source · ${esc(c.name)}</summary>
                <pre style="white-space:pre-wrap">${esc(r.source)}</pre></details>
                <p style="overflow-wrap:anywhere">Source SHA-256: <code>${esc(r.sourceSha256)}</code></p>
                ${a?`<h4>Exact saved portable artifact</h4>
                    <p style="overflow-wrap:anywhere">${esc(a.filename)}<br>Binary SHA-256: <code>${esc(a.binarySha256)}</code><br>
                    Stored-file SHA-256: <code>${esc(a.fileSha256)}</code></p>
                    <p>${a.totalWords} words · ${a.totalBytes} decoded bytes · ${a.storedBytes} stored bytes. Full-source form, not a stripped payload comparison.</p>
                    <table class="ns-table" data-testid="heap-counter-costs"><thead><tr><th>Component</th><th>Words</th><th>Bytes</th></tr></thead><tbody>
                    ${Object.entries(a.costs).map(([key,cost])=>`<tr><td>${esc(key)}</td><td>${cost.words}</td><td>${cost.bytes}</td></tr>`).join('')}
                    </tbody></table>
                    <details><summary>Embedded API, scalar schema and unbound references</summary>
                    <pre style="white-space:pre-wrap">${esc(JSON.stringify(a.api,null,2))}</pre></details>
                    <details><summary>Exact words, including unresolved placeholders and zero C-list</summary>
                    <pre style="max-height:20rem;overflow:auto">${esc(a.words.map((w,i)=>`${i}: ${hex(w)}`).join('\n'))}</pre></details>
                    <details><summary>Complete stored portable bytes</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(a.fileHex)}</pre></details>`:
                    '<p>No saved artifact claimed. No substitute name, GT, address or compiler repair was used.</p>'}
                <details><summary>Trusted compiler provenance and packaging operations</summary>
                <pre style="white-space:pre-wrap">${esc(JSON.stringify({compileSave:r.compileSave,operations:r.operations,destination:r.destination,unchanged:r.unchanged,execution:r.execution,hardware:r.hardware},null,2))}</pre></details>
                <p>Historical Requester and its DATA-dependent physical trial remain unchanged and held.
                Future Left/Right preparation and helper/output-service selection require separate review.</p>
            </section>`;
        } catch(error) {
            if(overlay.isConnected) content.textContent='Counter evidence unavailable: '+error.message+
                ' Nothing was changed. Close and reopen the review to retry.';
        }
    }
    async function portability(slot) {
        const view=state.inspection, owner=state.document;
        if(!view || !owner.rows.some(row=>row.slot===slot && row.kind==='lump')) return;
        const url=`/api/namespace/diagnostic/${encodeURIComponent(view.id)}/slot/${slot}/portability`;
        const overlay=dialog(`${view.name} slot ${slot} · LUMP portability evidence`,
            '<p role="status">Loading exact byte evidence…</p>');
        overlay.querySelector('section').style.maxWidth='1000px';
        const content=document.createElement('div');
        overlay.querySelector('section').insertBefore(content,overlay.querySelector('#nsDraftClose'));
        overlay.querySelector('[role=status]').remove();
        let report, records=[], offlineTrial=null, epoch=0;
        const accepts=()=>overlay.isConnected && state.document===owner;
        async function read(suffix='', options) {
            const response=await fetch(url+suffix,{cache:'no-store',...options});
            const data=await response.json();
            if(!response.ok || !data.ok) throw Error(data.error || 'Comparison unavailable');
            return data.evidence;
        }
        const formatWord=value=>value==null?'—':hex(value);
        const sectionLabel=name=>({allocation:'Allocation',header:'Header',instructions:'Instructions',
            embeddedAPI:'Embedded API frame',embeddedSource:'Embedded source',clist:'C-list',padding:'Padding'}[name] || name);
        function paint(retained=false) {
            const r=report;
            content.innerHTML=`<p role="status">Assigned: <strong>${esc(r.assignment)}</strong> · ${esc(r.namespaceName)} slot ${r.slot}. Library revisions do not replace this historical assignment.</p>
                <p>Inspection only · not live RAM · no binding, image generation or hardware operations.</p>
                <label>Saved library candidate <select id="portabilityCandidate"><option value="">Choose an exact saved revision</option>
                ${r.candidateOptions.map(item=>`<option value="${esc(item.filename)}"${r.candidate?.filename===item.filename?' selected':''}>${esc(item.filename)} · revision ${esc(item.revision ?? 'unavailable')}</option>`).join('')}</select></label>
                ${!r.candidateOptions.length?'<p>Candidate unavailable: no saved library revision for this abstraction.</p>':''}
                <p id="portabilityError" role="alert"></p>
                ${['reference','candidate'].map(key=>{
                    const item=r[key];
                    return `<details${key==='reference'?' open':''}><summary>${key==='reference'?'Reference · assigned historical bytes':'Candidate · saved revision, not adopted'}</summary>${item?`
                        <p style="overflow-wrap:anywhere">${esc(item.filename)}<br>SHA-256: <code>${esc(item.sha256)}</code><br>${esc(item.provenance)}<br>${esc(item.byteOrder)}</p>
                        ${item.layoutError?`<p>Layout unavailable: ${esc(item.layoutError)}</p>`:''}
                        <pre style="white-space:pre-wrap">${esc(JSON.stringify(item.layout?{header:item.layout.header,embeddedAPI:item.layout.embeddedAPI,embeddedSource:item.layout.embeddedSource}:null,null,2))}</pre>`:'<p>unavailable · choose a candidate; no substitution was made.</p>'}</details>`;
                }).join('')}
                <table class="ns-table" data-testid="portability-summary"><thead><tr><th>Byte section</th><th>Evidence</th><th>Reference words</th><th>Candidate words</th><th>Matching words</th></tr></thead><tbody>
                ${r.comparisons.map(c=>`<tr><td>${esc(sectionLabel(c.name))}</td><td>${esc(c.state)}</td><td>${c.referenceWords ?? '—'}</td><td>${c.candidateWords ?? '—'}</td><td>${c.matchingWords ?? '—'}</td></tr>`).join('')}</tbody></table>
                ${r.comparisons.filter(c=>c.differences).map(c=>`<details><summary>${esc(sectionLabel(c.name))} · ${c.differences.length} word differences</summary><pre style="max-height:18rem;overflow:auto">${c.differences.length?esc('Reference word : value → Candidate word : value\n'+c.differences.map(d=>`${d.referenceWord ?? '—'} : ${formatWord(d.reference)} → ${d.candidateWord ?? '—'} : ${formatWord(d.candidate)}`).join('\n')):'Every section word matches.'}</pre></details>`).join('')}
                <details><summary>All exact words and offsets</summary>${['reference','candidate'].map(key=>`<h4>${key}</h4><pre style="max-height:18rem;overflow:auto">${esc((r[key]?.words || []).map((w,i)=>`${i}: ${hex(w)}`).join('\n'))}</pre>`).join('')}</details>
                <h4>Evidence boundaries</h4>${r.representations.map(e=>`<p><strong>${esc(e.name)} · ${esc(e.state)}</strong> — ${esc(e.reason)}</p>`).join('')}
                ${offlineTrial?`<section data-testid="requester-offline-trial">
                    <h4>One-LUMP offline trial · ${esc(offlineTrial.state)}</h4>
                    <p>Retained offline measurement, not a new run. No board commands or live Namespace changes.</p>
                    <p><strong>Normal compile and save: ${esc(offlineTrial.compileSave.state)}</strong>.
                    Portable original unchanged: ${offlineTrial.portableOriginalUnchanged?'yes':'no'}.</p>
                    <p role="status">${esc(offlineTrial.firstIncompatibility || 'No binding incompatibility reported.')}</p>
                    <p>Candidate: ${esc(offlineTrial.candidate.filename)} · ${offlineTrial.candidate.words.length*4} bytes.
                    This is the retained trial input, independent of the library candidate selected above.</p>
                    <p>Placement: ${esc(offlineTrial.placement.state)}.
                    ${offlineTrial.placement.overlaps.map(o=>`Overlaps ${esc(o.name)} at slot ${o.slot}.`).join(' ')}</p>
                    <p>Execution: ${esc(offlineTrial.execution.state)} — ${esc(offlineTrial.execution.reason)}</p>
                    <details><summary>Portable API, explicit binding and exact bound words</summary>
                    <pre style="white-space:pre-wrap;max-height:22rem;overflow:auto">${esc(JSON.stringify({
                        sourceSha256:offlineTrial.compileSave.sourceSha256,
                        portableHash:offlineTrial.candidate.sha256,
                        embeddedAPI:offlineTrial.candidate.layout?.embeddedAPI,
                        binding:offlineTrial.binding,
                        placement:offlineTrial.placement,
                        otherBindings:offlineTrial.otherBindings,
                        untestedClaims:offlineTrial.untestedClaims},null,2))}</pre></details>
                </section>`:''}
                <p>Saved candidate bytes are not by themselves proof of portable packaging or successful destination binding.</p>
                <h4>${retained?'Retained review · '+esc(r.recordedAt):'Retain this comparison'}</h4>
                <p>Retaining creates a new immutable receipt with exact input words. It never overwrites a baseline or runs a trial. Notes are reviewer statements, not measured board results.</p>
                ${['allowedChanges','results','untestedClaims'].map(key=>`<label style="display:block">${esc({allowedChanges:'Allowed changes',results:'Reviewer results',untestedClaims:'Untested claims'}[key])} <textarea data-note="${key}" style="display:block;width:100%" ${retained?'readonly':''}>${esc(r[key].join('\n'))}</textarea></label>`).join('')}
                <button id="retainPortability" type="button" ${!r.candidate || retained?'disabled':''}>Retain new review</button>
                <p id="portabilitySaved" role="status">${retained?'Retained evidence only; no current-state recheck.':''}</p>
                <label>Retained reviews <select id="retainedPortability"><option value="">Current comparison</option>${records.map((item,i)=>`<option value="${i}"${retained && item.id===r.id?' selected':''}>${esc(item.recordedAt)} · ${esc(item.candidate.filename)} · ${esc(item.id)}</option>`).join('')}</select></label>`;
            content.querySelector('#portabilityCandidate').onchange=async event=>{
                const ticket=++epoch;
                try {
                    const next=await read(event.target.value?'?filename='+encodeURIComponent(event.target.value):'');
                    if(accepts() && ticket===epoch) { report=next;paint(); }
                } catch(error) { showError(error); }
            };
            content.querySelector('#retainedPortability').onchange=async event=>{
                ++epoch;
                if(event.target.value!=='') { report=records[Number(event.target.value)];paint(true); }
                else { try { report=await read();if(accepts())paint(); }catch(error){showError(error);} }
            };
            content.querySelector('#retainPortability').onclick=async event=>{
                const button=event.target, frozen=report, ticket=++epoch;
                const notes=Object.fromEntries(Array.from(content.querySelectorAll('[data-note]')).map(input=>[input.dataset.note,input.value.split('\n').filter(Boolean)]));
                button.disabled=true;
                try {
                    const saved=await read('',{method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'NamespaceDesign'},
                        body:JSON.stringify({filename:frozen.candidate.filename,sha256:frozen.candidate.sha256,...notes})});
                    if(!accepts()) return;
                    records.unshift(saved);
                    if(ticket===epoch) { report=saved;paint(true); }
                }catch(error){showError(error);button.disabled=false;}
            };
        }
        function showError(error) {
            if(!accepts()) return;
            const host=content.querySelector('#portabilityError') || content;
            host.textContent='Evidence request failed: '+error.message+' No executable, assignment or hardware data was changed. Reopen the comparison to retry.';
        }
        try {
            [report,records,offlineTrial]=await Promise.all([read(),read('?reviews=1'),read('?trial=1')]);
            if(accepts()) paint();
        }catch(error){showError(error);}
    }
    function inspect(slot) {
        ++sourceRequest;
        const row = slot===0 ? {slot:0, entryWord:0,
            metadataWords:metadata(), executable:false} :
            {...state.document.rows.find(r=>r.slot===slot), entryWord:slot*4,
                ...(!state.dirty ? {proposedDescriptor:state.projection.rows.find(r=>r.slot===slot)} : {})};
        dialog(`Namespace slot ${slot} — design inspection`,
            `<pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(JSON.stringify(row,null,2))}</pre><p>Design evidence only; not runtime memory or executable approval.</p>${row.kind==='lump'?`<button class="btn" onclick="NamespaceDesignV1.edit(${slot})">Edit placement</button><button class="btn" onclick="NamespaceDesignV1.preview(${slot})">Preview saved / bound bytes</button><button class="btn" onclick="NamespaceDesignV1.assigned(${slot})">Open assigned LUMP</button>`:''}`);
    }
    let previewEpoch = 0;
    function invalidatePreview() {
        if(root.NamespaceBindingWindows) root.NamespaceBindingWindows.invalidate();
        ++previewEpoch;
        const modal = document.getElementById('lumpHistoryPreviewModal');
        if (modal && modal.dataset.namespaceBindingPreview) {
            if (typeof root._closeLumpHistoryPreviewModal === 'function') root._closeLumpHistoryPreviewModal();
            const decode = document.getElementById('savedGtDecode');
            if (decode) decode.remove();
        }
    }
    async function bindingPreview(exact) {
        if (!state.active || !state.document) return null;
        const matches = state.document.rows.filter(row => row.kind === 'lump' &&
            row.selection?.filename === exact.filename && row.selection?.binaryHash === exact.binary_hash &&
            (exact.namespaceSlot == null || row.slot === exact.namespaceSlot));
        if (!matches.length) return null;
        if (matches.length !== 1) return {reason:'This revision has multiple placements. Open Preview from the desired Namespace slot.'};
        const row = matches[0], epoch = previewEpoch, profile = state.profile;
        const fingerprint = state.fingerprint, documentText = JSON.stringify(state.document);
        const accepts = () => epoch === previewEpoch && state.active && state.profile === profile &&
            state.fingerprint === fingerprint && JSON.stringify(state.document) === documentText;
        const context = {slot:row.slot, generation:row.sequence, profile:profileLabel(), fingerprint, accepts};
        if (state.dirty) return {...context, reason:'Namespace has unsaved changes. Bind this design explicitly to inspect its derivative.'};
        const response = await fetch(endpoint + '?binding_preview=1&profile=' + encodeURIComponent(profile) + designQuery(), {cache:'no-store'});
        const result = await response.json();
        if (!accepts()) throw Error('Namespace selection changed while opening preview. Reopen the selected slot.');
        if (!response.ok || !result.ok) throw Error(result.error || 'Binding inspection failed');
        if (result.fingerprint !== fingerprint)
            return {...context, reason:'Saved Namespace changed. Reload the design and reopen this preview.'};
        const item = result.bindingReport?.lists.find(item => item.slot === row.slot);
        return {...context, item, reason:item?.reason || 'Binding evidence unavailable. Bind explicitly first.'};
    }
    function preview(slot) {
        const row = state.document.rows.find(row => row.slot === slot);
        if (!row?.selection) return missingTarget(row, 'No exact saved revision selected.');
        document.getElementById('namespaceDesignDialog')?.remove();
        const s = row.selection;
        return root._lumpHistoryPreview(s.token, s.revision, 0, 0, 0, s.token,
            false, s.token, s.filename, true, {token:s.token, filename:s.filename,
                binary_hash:s.binaryHash, abstraction:row.name, namespaceSlot:slot});
    }
    let sourceRequest = 0;
    function threadSize(slot, value) {
        const row=state.document.rows.find(r=>r.slot===slot);
        const words=Number(value);
        if(!row || row.kind!=='thread' || state.saving) return;
        if(!root.ThreadDesign.supportedBodyWords.includes(words)) {
            root.alert('Choose a supported Thread allocation.');
            return;
        }
        if(row.words===words) return;
        row.words=words;
        changed();
    }
    function threadTargets() {
        return state.document.rows.filter(r=>r.kind==='lump' &&
            ['Resident','Lazy'].includes(r.policy) && r.selection?.filename &&
            r.selection?.binaryHash && r.selection?.token);
    }
    function thread(slot) {
        const row=state.document.rows.find(r=>r.slot===slot);
        if(!row || row.kind!=='thread' || slot===2 || state.saving) return;
        const targets=threadTargets();
        const options=selected=>{
            const available=targets.some(r=>r.slot===selected);
            const placeholder=selected && !available
                ? `Unavailable saved target · NS[${selected}]`
                : 'Select an exact saved LUMP';
            return `<option value="" ${available?'':'selected'} disabled>${esc(placeholder)}</option>`+
                targets.map(r=>`<option value="${r.slot}" ${r.slot===selected?'selected':''}>${esc(r.name)} · ${r.policy} · NS[${r.slot}]</option>`).join('');
        };
        dialog(`${row.name} — prepared continuation`,
            `<p>Choose the driver resumed in CR0 and the actor E capability placed in CR1. This changes only the draft; Save design before preparing simulation.</p>
            <label>Driver <select id="preparedThreadDriver">${options(row.preparedThread?.entrySlot)}</select></label>
            <label>Actor <select id="preparedThreadActor">${options(row.preparedThread?.actorSlot)}</select></label>
            <p>Resident and Lazy targets use their exact saved assignments. Selecting a Lazy target does not make it Resident or load it.</p>
            <label><input type="checkbox" id="preparedThreadFresh" ${Number.isInteger(row.preparedThread?.entryNia)?'checked':''}> Initialize a fresh starting context on boot/reboot</label>
            <label>Starting NIA <input id="preparedThreadNia" type="number" min="0" max="32766" step="1" value="${row.preparedThread?.entryNia ?? 0}"></label>
            <p>Fresh startup discards prior execution. With this unchecked, IDE boot leaves this Thread empty. NIA is relative to the entry LUMP's code, not its header.</p>
            <button class="btn" onclick="NamespaceDesignV1.setThread(${slot})">Use these bindings</button>`);
    }
    function setThread(slot) {
        const row=state.document.rows.find(r=>r.slot===slot);
        if(!row || row.kind!=='thread' || slot===2 || state.saving) return;
        const entrySlot=Number(document.getElementById('preparedThreadDriver').value);
        const actorSlot=Number(document.getElementById('preparedThreadActor').value);
        const targets=threadTargets();
        if(!targets.some(r=>r.slot===entrySlot) || !targets.some(r=>r.slot===actorSlot)) {
            root.alert('Choose an exact saved Driver and Actor from this Namespace. No bindings were changed.');
            return;
        }
        const fresh=document.getElementById('preparedThreadFresh').checked;
        const entryNia=Number(document.getElementById('preparedThreadNia').value);
        if(fresh && (!Number.isInteger(entryNia) || entryNia<0 || entryNia>=32767)) {
            root.alert('Starting NIA must be an integer from 0 to 32766.');
            return;
        }
        row.preparedThread={entrySlot,actorSlot,...(fresh?{entryNia}:{})};
        document.getElementById('namespaceDesignDialog').remove();
        changed();
    }
    const sourcePathValid = path => typeof path==='string' && path.length<=512 &&
        /^simulator\/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*\/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.cloomc$/.test(path);
    async function openObjectEditor(key, fingerprint, slot) {
        if (!Number.isInteger(slot)) throw Error('Select a Namespace object to edit.');
        await selectShared(key);
        if (!state.active || !state.document || state.fingerprint !== fingerprint)
            throw Error('The saved Namespace changed. Refresh Memory Glass before editing.');
        const row=state.document.rows.find(item=>item.slot===slot);
        if (!row) throw Error('The selected object is no longer in this Namespace.');
        if (state.inspection) return source(slot);
        if (row.kind==='lump') return source(slot);
        root.switchView('namespace');
        if (row.kind==='namespace') return;
        if (!['thread','mmio'].includes(row.kind)) throw Error('No designer exists for this object type.');
        definitionTarget(row);
    }
    function setMmio(slot, field, value) {
        const row=state.document.rows.find(item=>item.slot===slot);
        if (!row || row.kind!=='mmio' || state.saving || !['address','limit','sequence'].includes(field)) return;
        const text=String(value).trim();
        const number=/^(?:0x[0-9a-f]+|[0-9]+)$/i.test(text)?Number(text):NaN;
        const max=field==='sequence'?511:0xffffffff;
        if (!Number.isInteger(number) || number<0 || number>max) {
            root.alert(`Enter a whole number from 0 to ${max} (decimal or hexadecimal).`); return;
        }
        row[field]=number; changed();
    }
    function artixDeviceMap() {
        const groups=[
            ['LEDs','000','00F','000–003','4','Physical LED outputs only'],
            ['LUMP receiver','01C','02B','007–00A','4','Defined registers below'],
            ['Button inputs','030','03F','00C–00F','4','Register assignments / polarity pending'],
            ['Application UART','040','05F','010–017','8','TX, STATUS, RX, control assignments pending'],
            ['Timer','060','07F','018–01F','8','Ticks, time and alarm assignments pending'],
            ['Ethernet','100','1FF','040–07F','64','Reserved control window; interface pending'],
            ['HDMI text console','200','2FF','080–0BF','64','Reserved; 80 × 30 text-console objective']
        ];
        const table=(heads,rows)=>`<div style="overflow-x:auto;margin:12px 0"><table style="width:100%;border-collapse:collapse;text-align:left;font-size:12px"><thead><tr>${heads.map(h=>`<th scope="col" style="padding:8px;border-bottom:1px solid #777">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(v=>`<td style="padding:8px;border-bottom:1px solid #333;vertical-align:top">${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
        return `<h4>Artix7 · approved V1 MMIO map</h4>
            <p>Base <code>0x40000000</code> · inclusive word-offset limit <code>0x3FF</code><br>
            4 KiB hardware window · 1,024 register positions · <b>zero ordinary RAM</b></p>
            <p>Approved November 18, 2026. Address reservations are not proof of implementation in the loaded bitstream. All address ranges below are inclusive byte addresses; word indices are relative to Artix7.</p>
            <h4>Devices</h4>
            ${table(['Device','Byte addresses','Word indices / positions','Definition'],groups.map(([name,start,end,indices,count,note])=>[name,`<code>0x40000${start}<br>–0x40000${end}</code>`,`<code>${indices}</code><br>${count} positions`,note]))}
            <h4>LUMP receiver registers</h4>
            ${table(['Register','Byte address','Byte offset','Word index'],[
                ['DATA','0x4000001C','0x01C','0x007'],['STATE','0x40000020','0x020','0x008'],
                ['SELECTOR','0x40000024','0x024','0x009'],['TRANSACTION / COMMIT','0x40000028','0x028','0x00A']])}
            <p><b>0x40000028 is receiver commit, not Button.</b> Buttons begin at 0x40000030.</p>
            <details><summary>Reserved areas · no assigned device behavior</summary>
            ${table(['Byte addresses','Purpose'],[
                ['0x40000010–0x4000001B','Reserved'],['0x4000002C–0x4000002F','Gap after receiver'],
                ['0x40000080–0x400000FF','Reserved; not M-control'],['0x40000300–0x40000FFF','Expansion']])}
            <p>Reserved or unimplemented accesses must fail explicitly; no simulated fallback.</p></details>
            <h4>Separate hardware · ide.MControl</h4>
            <p><code>0xFFFFFF1C</code> · limit <code>0</code> · one 32-bit word · Boot.Services NS[14]. Outside Artix7, separately controlled for SecurityRegulator; no Artix7 alias.</p>
            <p>HDMI character storage (4,800 bytes), font storage and Ethernet packet buffers require separate memory budgets. Their control windows do not allocate backing storage.</p>
            <p>Source: <a href="/docs/reviews/boot-services-artix-device-approval.md" target="_blank" rel="noopener">Approved V1 MMIO definition</a>. Opening this map does not bind, activate, read or write hardware.</p>`;
    }
    function definitionTarget(row) {
        const status=state.dirty?'Current unsaved design':'Current Namespace design';
        let content=`<p>${esc(status)} · NS[${row.slot}] · ${esc(row.kind)}</p>`;
        if(row.kind==='mmio') {
            const artix=row.name==='Artix7';
            if(artix) {
                const missing=['address','limit'].filter(field=>row[field]==null);
                const mismatch=!missing.length && (row.address!==0x40000000 || row.limit!==0x3ff);
                if(missing.length || mismatch) content+=`<p role="status" style="border-left:3px solid #e9c46a;padding:10px;background:#e9c46a12"><b>Namespace configuration incomplete.</b> ${
                    missing.length?`Missing ${missing.join(' and ')} in this Namespace entry.`:
                    `This entry has address ${hex(row.address)} and limit ${hex(row.limit)}, which differ from the approved map.`}
                    Expected address <code>0x40000000</code>, limit <code>0x000003FF</code>.
                    Reconcile and save the Namespace entry before using it for a build. Viewing this map does not change saved values or activate hardware.</p>`;
                content+=artixDeviceMap();
            } else content+=`<h4>MMIO Designer</h4>
                ${[['address','Address'],['limit','Limit (word offset)'],['sequence','Sequence']].map(([field,label])=>
                    `<label style="display:block;margin:10px 0">${label} <input aria-label="${label}" value="${field==='address'?hex(row[field]):esc(row[field])}" ${state.saving?'disabled':''} onchange="NamespaceDesignV1.setMmio(${row.slot},'${field}',this.value)"></label>`).join('')}
                <p>Policy: ${esc(row.policy)}. Changes affect this Namespace draft only. Save the Namespace to retain them.</p>
                <p>Opening this designer does not read or write the device.</p>`;
        } else if(row.kind==='namespace-reference') {
            const projected=!state.dirty && state.projection?.rows.find(r=>r.slot===row.slot);
            const target=projected?.peerTarget;
            content+=`<h4>Peer Namespace reference — unbound</h4>
                <p>Target: ${esc(target?.name||row.name)} · ${esc(row.peer.profile)} · saved design ${esc(row.peer.designId)}</p>
                ${target?`<p>Current target table: ${target.slotCount} slots / ${target.tableWords} words.
                    Target fingerprint: ${esc(target.fingerprint)}. This is descriptive saved-design information, not a physical binding.</p>`:''}
                ${projected?.peerError?`<p role="alert">${esc(projected.peerError)}</p>`:''}
            <p>References an existing table. Allocates no duplicate table or executable LUMP.
                Bind freezes the pair's addresses and extents; Prepare consumes that snapshot.
                Neither action activates runtime authority.</p>
                <button class="btn" onclick="NamespaceDesignV1.peerReference(${row.slot})" ${state.saving?'disabled':''}>Change peer target</button>`;
        } else if(row.kind==='namespace') {
            content+=`<h4>Namespace table target</h4><p>${slotCount()} slots; four words per
                entry. Metadata: ${metadata().map(hex).join(' · ')}.</p>
                <table><thead><tr><th>Slot</th><th>Target</th><th>Kind</th><th>Policy</th></tr></thead><tbody>${
                    state.document.rows.map(r=>`<tr><td>${r.slot}</td><td><button class="btn btn-xs"
                        onclick="document.getElementById('namespaceDesignDialog').remove();NamespaceDesignV1.source(${r.slot})">${esc(r.name)}</button></td>
                        <td>${esc(r.kind)}</td><td>${esc(r.policy)}</td></tr>`).join('')}</tbody></table>
                <p>This is the current design table, not a substituted manifest or a live-memory claim.</p>`;
        } else if(row.kind==='thread') {
            content+=`<h4>Thread Designer</h4><p>Thread target · Allocation: ${esc(row.words)} words.
                Sequence: ${esc(row.sequence)}. Policy: ${esc(row.policy)}.</p>
                <label>Allocation (words) <select ${state.saving?'disabled':''} onchange="NamespaceDesignV1.threadSize(${row.slot},this.value)">
                ${root.ThreadDesign.supportedBodyWords.map(words=>`<option value="${words}" ${row.words===words?'selected':''}>${words}</option>`).join('')}</select></label>
                <p>Changes the draft only. Save and prepare a fresh image to apply the new size; running Thread memory is not resized.</p>
                <p>This is a configured Thread object, not an executable abstraction's source.</p>
                ${row.preparedThread?`<p>Entry: NS[${row.preparedThread.entrySlot}] · Actor E in CR1: NS[${row.preparedThread.actorSlot}] · ${Number.isInteger(row.preparedThread.entryNia)?`Fresh on boot · NIA ${row.preparedThread.entryNia}`:'Empty on IDE boot'}</p>`:''}
                ${row.slot!==2?`<button class="btn" onclick="NamespaceDesignV1.thread(${row.slot})">Prepare driver and actor</button>`:''}`;
        } else {
            content+=`<h4>Namespace entry definition</h4><pre>${esc(JSON.stringify(row,null,2))}</pre>
                <p>This entry definition is not executable source.</p>`;
        }
        dialog(`${profileLabel()} · NS[${row.slot}] · ${row.name}`,content);
    }
    function missingTarget(row, detail) {
        dialog(`${profileLabel()} · NS[${row.slot}] · ${row.name}`,
            `<p>${esc(detail)} No catalog or name-based replacement was selected. The editor and assigned artifact are unchanged.</p>
            ${row.kind==='lump'?`<button class="btn" onclick="NamespaceDesignV1.edit(${row.slot})">Select assigned LUMP</button>`:''}`);
    }
    async function source(slot, assignedArtifact=false) {
        const row=state.document.rows.find(r=>r.slot===slot);
        if (!row) return;
        if (state.inspection) {
            if (row.kind!=='lump') return dialog(`${state.inspection.name} · ${row.name}`,
                `<p>Exact original diagnostic object definition · read-only, not live RAM.</p>
                <pre>${esc(JSON.stringify(row,null,2))}</pre>`);
            const selectedDocument=state.document, ticket=++sourceRequest;
            root._explicitEditorNavigationClaimed=true;
            const guard=root._captureEditorWriteGuard('open diagnostic LUMP: '+row.name);
            try {
                return await root.openLumpInEditor(row.diagnosticArtifact.token,{
                    diagnosticArtifact:clone(row.diagnosticArtifact), namespaceAssignedOnly:true,
                    writeGuard:guard, accepts:()=>ticket===sourceRequest &&
                        state.document===selectedDocument && guard.accepts()});
            } catch(error) {
                if(ticket!==sourceRequest || state.document!==selectedDocument || !guard.accepts()) return;
                state.error='Open diagnostic LUMP failed: '+error.message+
                    ' No Namespace or hardware data was changed. Retry the slot.';
                render();
            }
            return;
        }
        state.focusedSlot=slot;
        root._lumpRepositoryFollowsExecution=true;
        state.focusedExecutionKey=typeof root._namespaceExecutionKey==='function'
            ? root._namespaceExecutionKey(typeof root._getLiveLumpState==='function'
                ? root._getLiveLumpState() : null) : '';
        const requestId=++sourceRequest;
        const profile=state.profile, documentAtStart=state.document;
        const rowAtStart=JSON.stringify(row);
        if(row.kind!=='lump') return definitionTarget(row);
        if(!row.selection || !row.selection.filename)
            return missingTarget(row,'No LUMP assigned.');
        root._explicitEditorNavigationClaimed=true;
        const guard=root._captureEditorWriteGuard('open Namespace target: '+row.name);
        const accepts=()=>requestId===sourceRequest && state.active && state.profile===profile &&
            state.document===documentAtStart && state.document.rows.includes(row) &&
            JSON.stringify(row)===rowAtStart && guard.accepts();
        try {
            const selected=row.selection || {};
            if(!/^[0-9a-f]{8}$/i.test(selected.token || '') ||
                !/^[^/\\]+\.lump$/.test(selected.filename || '') || selected.filename.includes('..') ||
                !/^[0-9a-f]{64}$/i.test(selected.binaryHash || ''))
                return missingTarget(row,'The assigned artifact lacks a complete filename, token and SHA-256 identity. Use Edit placement to select an exact artifact.');
            return await root._nsOpenDesignSelection(clone(row),slot,
                {accepts,writeGuard:guard,confirmReplacement:true});
        } catch(error) {
            if(!accepts()) return;
            state.error='Open Namespace target failed: '+error.message+
                ' Editor and Namespace placement were not replaced. Check the assigned artifact and retry.';
            render();
        }
    }
    function assigned(slot) {
        // Do not obscure the editor or its replacement-consent dialog with
        // the higher-z-index inspection overlay.
        const inspection = document.getElementById('namespaceDesignDialog');
        if (inspection) inspection.remove();
        return source(slot,true);
    }
    function authoring(slot) {
        return source(slot);
    }
    function clear(slot) {
        if(state.saving) return;
        const row=state.document.rows.find(r=>r.slot===slot);
        if(!row || !['lump','namespace-reference'].includes(row.kind) || row.boot) return;
        if(!root.confirm(`Remove ${row.name} from this design? ${row.kind==='namespace-reference'?'The referenced Namespace will not be deleted.':'Its saved LUMP and installed image will not be deleted.'}`)) return;
        state.document.rows=state.document.rows.filter(r=>r.slot!==slot);
        changed();
    }
    async function peerReference(slot) {
        if(state.loading || state.saving || !state.document) return;
        const documentAtStart=state.document;
        try {
            await loadCopies();
            if(state.document!==documentAtStart || state.loading || state.saving) return;
            const existing=state.document.rows.find(r=>r.slot===slot);
            if(existing && existing.kind!=='namespace-reference') return;
            const targetSlot=existing?slot:Array.from({length:slotCount()-3},(_,i)=>i+3)
                .find(s=>!state.document.rows.some(r=>r.slot===s));
            if(targetSlot==null) throw Error('No free Namespace slot is available.');
            const peers=copies.filter(c=>c.id!==state.designId);
            dialog(`Peer Namespace reference · Slot ${targetSlot}`,
                '<p>Choose an existing saved Namespace. This creates an unbound design reference, not another table or runtime grant.</p>'+
                (peers.length?peers.map(c=>`<p><button class="btn" onclick="NamespaceDesignV1.setPeerReference(${targetSlot},'${esc(c.id)}')">${esc(c.name)}</button></p>`).join(''):
                    '<p>No other saved Namespace designs are available.</p>'));
        } catch(error) { state.error=error.message; render(); }
    }
    function setPeerReference(slot, identifier) {
        if(state.loading || state.saving || !state.document || !Number.isInteger(slot) ||
                slot<3 || slot>=slotCount()) return;
        const peer=copies.find(c=>c.id===identifier && c.id!==state.designId);
        const existing=state.document.rows.find(r=>r.slot===slot);
        if(!peer || (existing && existing.kind!=='namespace-reference')) return;
        if(state.document.rows.some(r=>r.slot!==slot && r.name===peer.name)) {
            root.alert('This Namespace already has an entry with that name.'); return;
        }
        const row={slot,name:peer.name,kind:'namespace-reference',policy:'Resident',
            sequence:existing?.sequence||0,boot:false,authoring:{kind:'entry'},
            peer:{profile:peer.profile,designId:peer.id}};
        state.document.rows=state.document.rows.filter(r=>r.slot!==slot).concat(row)
            .sort((a,b)=>a.slot-b.slot);
        document.getElementById('namespaceDesignDialog')?.remove();
        changed();
    }
    async function edit(slot, preferred) {
        if(state.saving) return;
        ++sourceRequest;
        const original=state.document.rows.find(r=>r.slot===slot);
        if(original && original.kind!=='lump') return;
        const free=Array.from({length:slotCount()-3},(_,i)=>i+3).find(s=>!state.document.rows.some(r=>r.slot===s));
        const overlay=dialog(original?'Edit Namespace member':'Add LUMP to Namespace',
            `<label>Saved LUMP (optional)<select id="nsDraftLump" hidden><option value="">Unfinished / name only</option></select></label>
            <details id="nsDraftLumpMenu"><summary id="nsDraftLumpLabel" style="cursor:pointer;border:1px solid #777;padding:6px">Unfinished / name only</summary>
            <div id="nsDraftLumpChoices" style="max-height:240px;overflow:auto;display:flex;flex-direction:column;gap:4px;padding:6px 0"></div></details>
            <p id="nsDraftLumpStatus" role="status">Loading saved LUMPs…</p>
            <p><label>Pet name <input id="nsDraftName" maxlength="128" value="${esc(original?original.name:'')}" style="width:100%"></label></p>
            <p><label>Slot <input id="nsDraftSlot" type="number" min="3" max="${slotCount()-1}" value="${original?original.slot:preferred||free||''}"></label></p>
            <p><label>Policy <select id="nsDraftPolicy"><option>Lazy</option><option>Resident</option></select></label></p>
            <p><label><input id="nsDraftBoot" type="checkbox" ${original&&original.boot?'checked':''}> Boot target in this design</label></p>
            <p>Unfinished entries are allowed. Placement does not grant execution authority.</p>
            <p id="nsDraftError" role="alert"></p><button class="btn" id="nsDraftApply">${original?'Apply changes':'Add to Namespace (design)'}</button> `);
        const name=overlay.querySelector('#nsDraftName'), slotEl=overlay.querySelector('#nsDraftSlot');
        const policy=overlay.querySelector('#nsDraftPolicy'), picker=overlay.querySelector('#nsDraftLump');
        policy.value=original?original.policy:state.profile==='phase1'?'Resident':'Lazy';
        let selected=original && original.selection;
        // A catalog refresh must never disguise or replace the exact placement.
        if(selected) {
            const option=document.createElement('option');
            option.value='retained';
            option.textContent='Keep selected revision '+selected.revision+' — '+selected.filename;
            picker.appendChild(option);
            picker.value='retained';
        }
        let records=[];
        const menu=overlay.querySelector('#nsDraftLumpMenu');
        const pickerLabel=overlay.querySelector('#nsDraftLumpLabel');
        const choices=overlay.querySelector('#nsDraftLumpChoices');
        const pickerStatus=overlay.querySelector('#nsDraftLumpStatus');
        const syncChoices=()=>{
            pickerLabel.textContent=picker.selectedOptions[0].textContent;
            choices.replaceChildren();
            Array.from(picker.options).forEach(option=>{
                const button=document.createElement('button');
                button.type='button';
                button.className='btn';
                button.textContent=option.textContent;
                button.style.cssText='text-align:left;white-space:normal;overflow-wrap:anywhere';
                button.setAttribute('aria-pressed',String(option.value===picker.value));
                button.onclick=()=>{
                    picker.value=option.value;
                    picker.onchange();
                    syncChoices();
                    menu.open=false;
                    pickerLabel.focus();
                };
                choices.appendChild(button);
            });
        };
        menu.onkeydown=event=>{
            if(event.key==='Escape') {
                event.preventDefault();
                event.stopPropagation();
                menu.open=false;
                pickerLabel.focus();
            }
        };
        syncChoices();
        picker.onchange=()=>{
            if(picker.value==='retained') { selected=original.selection; return; }
            const record=records[Number(picker.value)];
            selected=picker.value===''?null:record ? {
                filename:record.filename, binaryHash:record.binary_hash || record.binaryHash,
                token:record.token, revision:record.lump_version || record.revision,
            }:null;
            if(record && picker.value!=='') name.value=record.abstraction || record.name || '';
        };
        overlay.querySelector('#nsDraftApply').onclick=()=>{
            const value=name.value.trim(), next=Number(slotEl.value);
            const error=overlay.querySelector('#nsDraftError');
            if(!value || /[\x00-\x1f\x7f]/.test(value) || !Number.isInteger(next) || next<3 || next>=slotCount() ||
                state.document.rows.some(r=>r!==original && (r.slot===next || r.name===value))) {
                error.textContent=`Choose a unique pet name and a free slot from 3 to ${slotCount()-1}.`; return;
            }
            if(original && next!==original.slot) {
                error.textContent='Clear and add a separate design placement to change its slot; existing bindings are not rewritten.'; return;
            }
            const row={slot:next,name:value,kind:'lump',policy:policy.value,sequence:original?original.sequence:0};
            if(original?.authoring) row.authoring=clone(original.authoring);
            if(selected) row.selection=clone(selected);
            const boot=overlay.querySelector('#nsDraftBoot').checked;
            if(original && original.boot && !boot) {
                error.textContent='Select another member as boot target first.'; return;
            }
            if(boot) {
                row.boot=true;
                state.document.rows.forEach(r=>{if(r.boot) r.boot=false;});
            }
            state.document.rows=state.document.rows.filter(r=>r!==original).concat([row]).sort((a,b)=>a.slot-b.slot);
            overlay.remove(); changed();
            save();
        };
        name.focus();
        try {
            const response=await fetch('/api/lumps/list');
            if(!response.ok) throw Error('Saved LUMP list unavailable; name-only placement remains available');
            const data=await response.json();
            records=root._nsLatestPlacementLumps(Array.isArray(data)?data:(data.lumps || []));
            records.forEach((r,i)=>{
                const option=document.createElement('option');
                option.value=String(i); option.textContent=(r.abstraction || r.name || r.filename)+' — '+r.filename;
                picker.appendChild(option);
            });
            syncChoices();
            pickerStatus.textContent=records.length ? 'Choose a saved LUMP. Nothing changes until Apply changes.' :
                'No saved LUMPs were returned. No binary has been selected.';
        } catch(e) {
            pickerStatus.textContent='Saved LUMPs could not be loaded. Close and reopen this dialog to retry.';
            overlay.querySelector('#nsDraftError').textContent=e.message;
        }
    }
    function showBindingFailure(message) {
        state.error=message;
        // A request-wide failure is not evidence that every C-list failed.
        // Remove provisional results and present one actionable explanation.
        root.NamespaceBindingWindows?.invalidate();
        dialog('Namespace binding blocked',
            `<p><strong>Namespace: ${esc(profileLabel())}</strong></p>`+
            `<p role="alert" style="white-space:pre-wrap">${esc(message)}</p>`+
            (/Peer Namespace references are design-only and unbound/.test(message)
                ? '<button class="btn" onclick="document.getElementById(\'namespaceDesignDialog\').remove();NamespaceDesignV1.save(false)">Save design only</button><p>This saves the Namespace draft without binding, preparing an image, or running anything.</p>'
                : '')+
            (/changed in another tab|Saved design changed/.test(message)
                ? '<button class="btn" onclick="NamespaceDesignV1.reloadSaved()">Reload saved design</button><p>Reload does not save, bind, or run anything. Unsaved Namespace edits are never overwritten.</p>'
                : ''));
        document.getElementById('namespaceDesignDialog').dataset.bindingFailure='true';
    }
    function acceptSavedResult(result, bindNow = false) {
        accept(result);
        if (!bindNow) {
            state.error='Placement saved. Portable LUMPs unchanged; no GTs were bound. Click Bind Namespace Design to create local bindings. Nothing was activated.';
            return;
        }
        root.DesignSimulation?.bindingChanged();
        if (result.bindingReport && root.NamespaceBindingWindows) {
            root.NamespaceBindingWindows.show(result.bindingReport);
            const st=result.bindingReport.status;
            if (st==='partial' || st==='unresolved') {
                state.error='Namespace saved. Not ready: unresolved references. See the named references and reasons in the C-list windows. No running session was changed.';
            } else if (st !== 'complete') {
                state.error='Namespace saved. Not ready: binding validation is blocked. See the C-list windows for the exact reasons. No runtime image was changed.';
            } else {
                state.error='Namespace saved. Binding checks passed. Simulation preparation is still required; nothing was run.';
            }
        } else {
            showBindingFailure('Design saved, but binding results are unavailable. Reload the IDE and bind again. No runtime image was changed.');
        }
        if (result.bindingCleanup && !result.bindingCleanup.ok) {
            state.error += ' Design save completed, but obsolete binding cleanup stopped: ' +
                result.bindingCleanup.reason + '. Retry cleanup from LUMP History.';
        }
    }
    async function save(bindNow = false) {
        if(state.inspection) { state.error='Diagnostic inspection is read-only. Nothing was saved or bound.'; render(); return; }
        if(state.saving || !state.document) return;
        bindNow = bindNow === true;
        // Stop old execution before the first await. Failed or partial binds
        // must not leave a pre-bind image available for reuse either.
        if (bindNow) root.DesignSimulation?.bindingChanged();
        state.saving=true; state.bindingNow=bindNow; state.error=''; render();
        let nodeVerified=false;
        try {
            if(bindNow){
                root.NamespaceBindingWindows?.progress({type:'started'});
                await paintBindingProgress();
            }
            if (!root.NamespaceIdeNode) throw Error('IDE node setting is unavailable. Reload the page before saving.');
            if (!await root.NamespaceIdeNode.savePending()) {
                const message='Namespace save stopped: IDE node was not saved. Binding did not run; your Namespace edits are retained. Resolve the IDE node setting, then retry.';
                if(bindNow) showBindingFailure(message); else state.error=message;
                return;
            }
            nodeVerified=true;
            const result = await request('PUT',{fingerprint:state.fingerprint,document:clone(state.document),bind:bindNow});
            acceptSavedResult(result, bindNow);
        }
        catch(e) { const stale=/changed in another tab|Saved design changed/.test(e.message);
            const message=stale
            ? 'The saved Namespace changed after this tab loaded it. Binding did not run. Click Reload saved design, then Run to test the saved Factory Build, or Bind again if you intended to create new bindings. Your local draft is retained; no executable image or hardware was changed.'
            : e.message+'\n\n'+
            (/Peer Namespace references are design-only and unbound/.test(e.message)
                ? 'This request did not save or bind the Namespace. '
                : 'Namespace save/binding was not confirmed. ')+
            (nodeVerified?'The separate IDE node setting was verified saved. ':'The IDE node save step was not confirmed. ')+
            'No executable image was changed. Your Namespace draft is retained.';
            if(bindNow) showBindingFailure(stale ? e.message+'. '+message : message); else state.error=message;
        }
        finally { state.saving=false; render(); }
    }
    function capacity(value) {
        if(state.saving || !state.document || !['ascending','phase1'].includes(state.profile)) return;
        const n=Number(value);
        if(!Number.isInteger(n) || n<16 || n>4096 || state.document.rows.some(r=>r.slot>=n)) {
            state.error='Choose 16–4096 slots, including every occupied slot. No rows were removed.';
            render(); return;
        }
        state.document.slotCount=n; changed();
    }
    async function advanceSavedRevision(rows) {
        if(state.saving || state.dirty) throw Error('Namespace design has unsaved edits; preserve and save them before realignment.');
        const result = await request('PUT',{fingerprint:state.fingerprint,
            document:{...clone(state.document),rows:clone(rows)}});
        acceptSavedResult(result);
        render();
    }
    async function newSelfTestRevision() {
        const profile=state.profile, documentAtStart=state.document;
        if(!state.active || !documentAtStart) return;
        try {
            await root.openSourceFile('api/namespace/selftest-source', {
                accepts:()=>state.active && state.profile===profile && state.document===documentAtStart,
                showEditor:true,propagateError:true,
                reason:'Create a new ide.SelfTest revision from the canonical SelfTest body with explicit callable identity. Review before replacing the editor. Compile and approve Save LUMP separately; no historical binary or Namespace selection is changed by opening this source.'
            });
        } catch(error) {
            state.error='Could not open corrected SelfTest source: '+error.message+'. Nothing was saved; retry.';
            render();
        }
    }
    async function inspectSavedBindings(){
        if(state.dirty || state.saving || state.loading){
            state.error='Inspection uses the saved design. Save or discard your draft before inspecting; no draft was changed.';
            render();return;
        }
        const key=selectionKey(),fingerprint=state.fingerprint;
        try{
            const response=await fetch(endpoint+'?binding_preview=1&profile='+state.profile+designQuery(),{cache:'no-store'});
            const result=await response.json();
            if(!response.ok || !result.ok)throw Error(result.error||'Saved bindings are unavailable');
            if(key!==selectionKey() || fingerprint!==state.fingerprint || result.fingerprint!==fingerprint)
                throw Error('Namespace selection changed. Reload the saved design and retry inspection');
            if(!result.bindingReport)throw Error('No saved binding report is available. Bind this design explicitly first');
            root.NamespaceBindingWindows.show(result.bindingReport);
        }catch(error){
            state.error='Binding inspection failed: '+error.message+'. No saved design or runtime was changed.';
            render();
        }
    }
    root.NamespaceDesignV1={state,render,refreshHeader,load,reloadSaved,save,edit,inspect,source,assigned,authoring,thread,threadSize,setThread,clear,setProfile,snapshot,renderRows,policy,boot,addFromOriginal,identity,capacity,advanceSavedRevision,newSelfTestRevision,bindingPreview,preview,selectCopy,duplicateNamespace,designQuery,prepareLoad,openObjectEditor,setMmio,showInformation,peerReference,setPeerReference,refreshLibrary,portability,heapCounterReview,inspectSavedBindings};
    if(typeof document!=='undefined') {
        root.NamespaceDesignV1.selectShared=selectShared;
        root.NamespaceDesignV1.selectionKey=selectionKey;
        root.addEventListener?.('storage', event=>{
            if(event.key===root.NamespaceSelection?.designKey && event.newValue &&
                    event.newValue!==selectionKey())
                selectShared(event.newValue).catch(error=>{
                    state.error=error.message; publishSelection(); render();
                });
        });
        const initialize = () => {
            // An evidence-only deep link does not select a Namespace or LUMP.
            if(new URLSearchParams(root.location?.search || '').get('packagingReview')==='heap-counter')
                heapCounterReview();
            // The catalog belongs to every profile, including Original, which
            // does not call load() for an ascending design document.
            loadCopies().then(syncNamespacePicker).catch(error=>{
                root.alert('Could not load saved Namespace choices: '+error.message+
                    '. No saved data was changed. Reopen the IDE to retry.');
            });
            const linkedDesign=new URLSearchParams(root.location?.search || '').get('namespaceDesign');
            const selected=linkedDesign ? 'namespace:copy:'+linkedDesign : root.NamespaceSelection?.current();
            if (selected && selected!==selectionKey()) {
                selectShared(selected).catch(error=>{state.error=error.message;render();});
                return;
            }
            publishSelection();
            const capacity = document.getElementById('bootCapacityPanel');
            if (capacity) capacity.hidden = state.active;
            render();
        };
        if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',initialize);
        else initialize();
    }
})(typeof window!=='undefined'?window:globalThis);
