/* Explicit saved-library export and reviewed official import; no hardware calls. */
(function(root) {
    'use strict';
    const API='/api/namespace/promotion/';
    async function request(path, body) {
        const response=await fetch(API+path, body===undefined ? {cache:'no-store'} : {
            method:'POST', headers:{'Content-Type':'application/json','X-Requested-With':'NamespaceDesign'},
            body:JSON.stringify(body),
        });
        const data=await response.json();
        if(!response.ok || data.ok===false) throw Error(data.error || 'Promotion request failed. Nothing was confirmed.');
        return data;
    }
    async function open(identifier) {
        if(root.NamespaceDesignV1?.state.dirty || root.NamespaceDesignV1?.state.saving) {
            root.alert('Save your current Namespace draft first. Nothing was promoted.');
            return;
        }
        document.getElementById('libraryPromotionDialog')?.remove();
        const dialog=document.createElement('dialog');
        dialog.id='libraryPromotionDialog';
        dialog.style.cssText='background:#12121f;color:#ddd;border:1px solid #777;border-radius:8px;padding:24px;width:min(640px,90vw);max-height:85vh;overflow:auto';
        dialog.innerHTML=`<h2>Promote saved designs</h2>
            <p id="libraryPromotionEnvironment" role="status">Checking this environment…</p>
            <p>Transfer saved Namespace designs, peer references, and their exact selected LUMP binaries.
            No recompilation, binding, image loading, or hardware operation.</p>
            <section><h3>1. Export from development</h3>
            <p id="libraryPromotionExportNote"></p><a id="libraryPromotionExport" download>Export selected design and dependencies</a></section>
            <section><h3>2. Review on the official IDE</h3>
            <label>Promotion package <input id="libraryPromotionFile" type="file" accept=".json,application/json"></label>
            <pre id="libraryPromotionReview" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>
            <label id="libraryPromotionReplaceLabel" hidden><input type="checkbox" id="libraryPromotionReplace">
            Replace the existing design records listed above. Their prior durable snapshot is retained.</label>
            <p>Imported binaries remain subject to the normal compiler/admission checks. Promotion does not approve execution.</p>
            <button id="libraryPromotionImport" disabled>Confirm import to official IDE</button></section>
            <p id="libraryPromotionMessage" role="status"></p><p id="libraryPromotionError" role="alert"></p>
            <button id="libraryPromotionClose">Close</button>`;
        document.body.appendChild(dialog);
        dialog.showModal();
        const get=id=>dialog.querySelector('#libraryPromotion'+id);
        get('Close').onclick=()=>dialog.close();
        dialog.addEventListener('close',()=>dialog.remove());
        const link=get('Export');
        if(identifier) link.href=API+'export?design='+encodeURIComponent(identifier);
        else { link.hidden=true; get('ExportNote').textContent='Select a saved named Namespace to export. Imports do not require a selection.'; }
        let environment, packageData, review, busy=false;
        const importButton=get('Import');
        const ready=()=>{importButton.disabled=busy || environment!=='official' || !review ||
            (review.replacements.length>0 && !get('Replace').checked);};
        get('Replace').onchange=ready;
        // Do not abandon an in-flight official write or imply that closing
        // cancels a request already received by the server.
        dialog.addEventListener('cancel',event=>{if(busy) event.preventDefault();});
        get('File').onchange=async()=>{
            packageData=null; review=null; ready();
            get('Error').textContent=''; get('Review').textContent='';
            get('ReplaceLabel').hidden=true; get('Replace').checked=false;
            try {
                const file=get('File').files[0];
                if(!file) return;
                if(file.size>64*1024*1024) throw Error('Promotion package exceeds 64 MiB.');
                get('Message').textContent='Checking exact files and destination conflicts. Nothing is being imported.';
                const candidate=JSON.parse(await file.text());
                const result=await request('preview',candidate);
                packageData=candidate; review=result;
                get('Review').textContent=[
                    'Namespaces: '+result.namespaces.map(n=>n.name).join(', '),
                    result.binaries+' exact saved LUMP binaries; '+result.changes.length+' changed/new files.',
                    ...(result.replacements.length ? ['Existing design records to replace:',...result.replacements] : []),
                    ...(result.unfinished.length ? ['Still unfinished (not repaired by promotion):',...result.unfinished] : []),
                    result.note,
                ].join('\n');
                get('ReplaceLabel').hidden=!result.replacements.length;
                get('Message').textContent=environment==='official'
                    ? 'Review complete. Nothing has been imported.'
                    : 'Open this dialog on the official IDE and choose this same exported package to import.';
                ready();
            } catch(error) { get('Error').textContent=error.message; get('Message').textContent=''; }
        };
        importButton.onclick=async()=>{
            if(importButton.disabled) return;
            busy=true; ready(); get('Close').disabled=true; get('File').disabled=true;
            get('Message').textContent='Importing reviewed saved designs and confirming durable storage…';
            get('Error').textContent='';
            try {
                await request('import',{package:packageData,review:review.review,
                    replaceDesigns:get('Replace').checked,confirm:true});
                review=null;
                get('Message').textContent='Imported and durably saved on the official IDE. No hardware changed. Close this dialog and select the imported Namespace.';
                await root.NamespaceDesignV1?.refreshLibrary();
            } catch(error) {
                get('Error').textContent=error.message;
                get('Message').textContent='Import was not confirmed. Re-read the destination before retrying.';
                review=null;
            } finally {busy=false; ready(); get('Close').disabled=false;get('File').disabled=false;}
        };
        try {
            const status=await request('status');
            environment=status.environment;
            get('Environment').textContent=environment==='official'
                ? 'Official IDE · saved library backed by App Storage · explicit promotion only'
                : 'Development workspace · does not overwrite the official saved library';
            ready();
        } catch(error) {get('Error').textContent=error.message;}
    }
    root.LibraryPromotion={open};
})(window);
