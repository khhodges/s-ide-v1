(function(root){
    'use strict';
    var layer=null, bar=null, wins=[], z=10, STEP=28, currentReport=null, heapMapByThread={}, heapMapKey=null, heapMapPending=null;
    function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=String(text);return e;}
    function qualifiedTupleName(abstractionName,tupleName){
        var a=(abstractionName||'').trim(), t=(tupleName||'').trim();
        if(a&&t) return a+'.'+t;
        return t||a||'';
    }
    function formatOffsetSpan(offset,words){
        var n=Number(words)||1;
        return n>1?('+'+offset+'..+'+(offset+n-1)):('+'+offset);
    }
    function sortedRanges(list){
        var ranges=(list&&list.tuples&&Array.isArray(list.tuples.ranges))?list.tuples.ranges.slice():[];
        ranges.sort(function(a,b){return (Number(a.offset)||0)-(Number(b.offset)||0);});
        return ranges;
    }
    function buildHeapMap(report){
        var map={};
        var lists=(report&&Array.isArray(report.lists))?report.lists:[];
        lists.forEach(function(list){
            if(!list||!list.tuples||list.tuples.status!=='bound') return;
            var slot=list.tuples.threadSlot==null?2:Number(list.tuples.threadSlot);
            var threadName=list.tuples.threadName||'Boot.Thread';
            if(!map[slot]) map[slot]={threadSlot:slot,threadName:threadName,ranges:[],byOffset:{}};
            var absName=list.name||list.filename||('NS['+list.slot+']');
            sortedRanges(list).forEach(function(r){
                var off=Number(r.offset)||0, words=Number(r.words)||1;
                var qName=qualifiedTupleName(absName,r.name);
                var fields=Array.isArray(r.fields)?r.fields:[];
                var entry={
                    offset:off, endOffset:off+words-1, words:words,
                    abstractionName:absName, tupleName:r.name||'',
                    qualifiedName:qName, fields:fields
                };
                map[slot].ranges.push(entry);
                if(fields.length){
                    var cursor=off;
                    fields.forEach(function(f){
                        var fOff=(f&&f.offset!=null&&Number.isFinite(Number(f.offset)))?Number(f.offset):cursor;
                        var fWords=Number(f&&(f.words!=null?f.words:f.size))||1;
                        cursor=fOff+fWords;
                        for(var k=0;k<fWords;k++){
                            map[slot].byOffset[fOff+k]={
                                offset:fOff+k, baseOffset:off, words:words,
                                abstractionName:absName, tupleName:r.name||'',
                                qualifiedName:qName,
                                fieldName:(f&&f.name)||'',
                                wordLabel:(f&&f.name)?(qName+'.'+f.name+(fWords>1?'['+k+']':'')):qName
                            };
                        }
                    });
                }
                for(var w=0;w<words;w++){
                    if(!map[slot].byOffset[off+w]){
                        map[slot].byOffset[off+w]={
                            offset:off+w, baseOffset:off, words:words,
                            abstractionName:absName, tupleName:r.name||'',
                            qualifiedName:qName,
                            fieldName:'',
                            wordLabel:words>1?(qName+'['+w+']'):qName
                        };
                    }
                }
            });
        });
        Object.keys(map).forEach(function(k){
            map[k].ranges.sort(function(a,b){return a.offset-b.offset;});
        });
        return map;
    }
    function refreshOpenThreadView(){
        if(typeof root.updateCRDetail!=='function') return;
        var el=typeof document!=='undefined'?document.getElementById('crDetailContent'):null;
        if(!el) return;
        if(el.classList.contains('crd-content-thread') || el.querySelector('.thread-layout-view') ||
           el.querySelector('.lump-code-row') || el.querySelector('.crd-disasm-row') ||
           el.querySelector('[data-lump-disasm]') || el.querySelector('.ns-mem-table')){
            try{ root.updateCRDetail(); }catch(_){}
        }
    }
    function setHeapMap(report,key){
        heapMapByThread=buildHeapMap(report);
        if(key!==undefined) heapMapKey=key;
        else if(report&&report.fingerprint) heapMapKey=String(report.fingerprint);
        else if(!report) heapMapKey=null;
        refreshOpenThreadView();
        return heapMapByThread;
    }
    function ensureThreadHeapMap(simOrMeta){
        var cfg=(simOrMeta&&simOrMeta.simulationConfiguration)?simOrMeta.simulationConfiguration:simOrMeta;
        if(!cfg||typeof cfg!=='object') return Promise.resolve(heapMapByThread);
        var profile=cfg.designProfile||cfg.profile||'ascending';
        var designId=cfg.designId||'';
        var fp=cfg.sourceNamespaceFingerprint||cfg.fingerprint||'';
        var key=profile+':'+designId+':'+fp;
        if(heapMapKey===key && Object.keys(heapMapByThread).length) return Promise.resolve(heapMapByThread);
        if(heapMapPending && heapMapPending.key===key) return heapMapPending.promise;
        if(typeof fetch!=='function') return Promise.resolve(heapMapByThread);
        var url='/api/namespace/design-v1?profile='+encodeURIComponent(profile)+'&binding_preview=1'
            +(designId?'&design='+encodeURIComponent(designId):'');
        var promise=fetch(url,{cache:'no-store',headers:{'X-Requested-With':'NamespaceDesign'}})
            .then(function(r){return r.ok?r.json():null;})
            .then(function(data){
                if(data&&data.ok&&data.bindingReport){
                    return setHeapMap(data.bindingReport,key);
                }
                return heapMapByThread;
            })
            .catch(function(){return heapMapByThread;})
            .finally(function(){
                if(heapMapPending && heapMapPending.key===key) heapMapPending=null;
            });
        heapMapPending={key:key,promise:promise};
        return promise;
    }
    function getThreadHeapRanges(threadSlot){
        var entry=heapMapByThread[threadSlot==null?2:Number(threadSlot)];
        return entry?entry.ranges.slice():[];
    }
    function getThreadHeapTuple(threadSlot,cr5Offset){
        var entry=heapMapByThread[threadSlot==null?2:Number(threadSlot)];
        if(!entry) return null;
        return entry.byOffset[Number(cr5Offset)]||null;
    }
    function getThreadHeapSnapshot(threadSlot){
        var entry=heapMapByThread[threadSlot==null?2:Number(threadSlot)];
        if(!entry) return null;
        var byOffset={}, byBase={}, hasAny=false;
        Object.keys(entry.byOffset).forEach(function(k){
            var info=entry.byOffset[k];
            if(info && (info.wordLabel||info.qualifiedName)){
                byOffset[k]=info.wordLabel||info.qualifiedName;
                hasAny=true;
            }
        });
        entry.ranges.forEach(function(r){
            if(r && r.qualifiedName){
                byBase[r.offset]=r.qualifiedName;
                hasAny=true;
            }
        });
        return hasAny ? { byOffset: byOffset, byBase: byBase } : null;
    }
    function hex(v){
        if(typeof v==='number'&&Number.isFinite(v)) return '0x'+(v>>>0).toString(16).toUpperCase().padStart(8,'0');
        return null;
    }
    function gtCell(v,unresolvedLabel){
        var h=hex(v); if(h) return el('td',null,h);
        if(v==null) return el('td','nsbw-unres',unresolvedLabel);
        return el('td',null,String(v));
    }
    function shortFp(fp){fp=fp==null?'':String(fp);return fp.length>12?fp.slice(0,12)+'…':fp||'(none)';}
    function front(w){
        wins.forEach(function(x){x.classList.remove('nsbw-front');});
        w.style.zIndex=String(++z); w.classList.add('nsbw-front');
    }
    function clamp(w){
        var vw=root.innerWidth||1024, maxX=Math.max(0,vw-w.getBoundingClientRect().width-8);
        var x=Math.min(Math.max(0,parseFloat(w.style.left)||0),maxX);
        var y=Math.min(Math.max(0,parseFloat(w.style.top)||0),
            Math.max(0,(root.innerHeight||768)-48));
        w.style.left=x+'px'; w.style.top=y+'px';
    }
    function cascade(){
        var vh=root.innerHeight||768, vw=root.innerWidth||1024;
        wins.forEach(function(w,i){
            var maxX=Math.max(0,vw-Math.min(560,vw-24)-12);
            var x=Math.min(12+i*STEP,maxX), y=12+i*STEP;
            w.style.left=x+'px'; w.style.top=y+'px';
            w.style.zIndex=String(++z); w.classList.remove('nsbw-front');
        });
        if(wins.length) front(wins[wins.length-1]);
        void vh;
    }
    function drag(w,handle){
        handle.addEventListener('pointerdown',function(ev){
            if(ev.target.closest('button,a,input,select,textarea')) return;
            if(ev.button!=null&&ev.button>0) return;
            front(w);
            var sx=ev.clientX, sy=ev.clientY, ox=parseFloat(w.style.left)||0, oy=parseFloat(w.style.top)||0;
            try{handle.setPointerCapture(ev.pointerId);}catch(e){}
            function mv(e){w.style.left=(ox+e.clientX-sx)+'px';w.style.top=(oy+e.clientY-sy)+'px';}
            function up(){handle.removeEventListener('pointermove',mv);handle.removeEventListener('pointerup',up);handle.removeEventListener('pointercancel',up);clamp(w);}
            handle.addEventListener('pointermove',mv);handle.addEventListener('pointerup',up);handle.addEventListener('pointercancel',up);
            ev.preventDefault();
        });
    }
    function close(w){
        var i=wins.indexOf(w); if(i<0) return;
        wins.splice(i,1); w.remove();
        if(wins.length){var t=wins[wins.length-1];front(t);t.focus();}
        else closeAll();
    }
    function makeWin(list,i){
        var id='nsbw-'+i, anyOpen=list&&Array.isArray(list.calls)&&list.calls.some(function(c){return c&&c.status!=='bound';}), st=list&&['binding','bound','unresolved','partial'].includes(list.status)?list.status:'blocked'; if(st==='bound'&&anyOpen) st='partial';
        var w=el('div','nsbw-win'); w.setAttribute('role','dialog'); w.setAttribute('aria-modal','false');
        w.setAttribute('aria-labelledby',id+'-t'); w.tabIndex=-1;
        var t=el('div','nsbw-title'); var h=el('h2',null,'C-list slot '+(list.slot==null?'?':list.slot)+' — '+(list.name||list.filename||'(unnamed)'));
        h.id=id+'-t'; t.appendChild(h); t.appendChild(el('span','nsbw-badge nsbw-'+st,st));
        var x=el('button','nsbw-btn','Close'); x.type='button'; x.setAttribute('aria-label','Close '+h.textContent);
        x.addEventListener('click',function(){close(w);}); t.appendChild(x); w.appendChild(t);
        var b=el('div','nsbw-body');
        if(list.filename) b.appendChild(el('p','nsbw-meta','File: '+list.filename));
        if(list.reason) b.appendChild(el('p','nsbw-reason',list.reason));
        if(list.tuples){
            var heap=el('section','nsbw-heap'); heap.setAttribute('aria-label','CR5 heap binding');
            var hStatus=list.tuples.status||'unresolved';
            heap.appendChild(el('h3',null,'CR5 Heap — '+hStatus));
            if(hStatus==='bound'){
                heap.appendChild(el('p','nsbw-reason',
                    (list.tuples.threadName||'Boot.Thread')+' (NS['+(list.tuples.threadSlot==null?'2':list.tuples.threadSlot)+']) · '+
                    'CR5 words '+list.tuples.baseOffset+'–'+list.tuples.endOffset+' ('+(list.tuples.requiredWords*4)+' bytes) · '+
                    list.tuples.accessCount+' tuple accesses · '+
                    (list.tuples.initializedWords==null?list.tuples.requiredWords:list.tuples.initializedWords)+
                    ' words initialized on fresh preparation.'));
                var ranges=sortedRanges(list);
                if(ranges.length){
                    var allocs=el('details');
                    allocs.open=true;
                    allocs.appendChild(el('summary',null,'Reserved CR5 heap allocations ('+ranges.length+' tuples, by offset)'));
                    var at=el('table','nsbw-table'), ahr=el('tr');
                    ['CR5 offset','Abstraction.Tuple','Words','Initial values'].forEach(function(s){ahr.appendChild(el('th',null,s));});
                    var ath=el('thead');ath.appendChild(ahr);at.appendChild(ath);var abd=el('tbody');
                    ranges.forEach(function(r){
                        var tr=el('tr');
                        tr.appendChild(el('td',null,formatOffsetSpan(r.offset,r.words)));
                        tr.appendChild(el('td',null,qualifiedTupleName(list.name||list.filename,r.name)));
                        tr.appendChild(el('td',null,String(r.words)));
                        var vals=Array.isArray(r.fields)?r.fields.map(function(f){return f.name+'='+f.initial;}).join(', '):'';
                        tr.appendChild(el('td',null,vals));
                        abd.appendChild(tr);
                    });
                    at.appendChild(abd);allocs.appendChild(at);heap.appendChild(allocs);
                }
            }else{
                heap.appendChild(el('p','nsbw-reason',
                    list.tuples.requiredWords+' private words ('+(list.tuples.requiredWords*4)+
                    ' bytes); '+list.tuples.accessCount+' tuple accesses. '+
                    (list.tuples.reason||'Explicit Thread/local-instance preparation is required.')));
            }
            if(Array.isArray(list.tuples.requirements)){
                var declarations=el('details');declarations.appendChild(el('summary',null,'Declared private schema'));
                declarations.appendChild(el('p','nsbw-meta',
                    hStatus==='bound'
                        ?'Compiler-private field names below are bound to the explicit CR5 offsets shown above.'
                        :'Compiler-private field names below are not allocated addresses. Inspect the saved source for the application’s named values.'));
                declarations.appendChild(el('pre','nsbw-meta',JSON.stringify(list.tuples.requirements,null,2)));
                heap.appendChild(declarations);
            }
            b.appendChild(heap);
        }
        if(Array.isArray(list.boundWords) && typeof root._openBoundLumpInspection==='function'){
            var inspect=el('button','nsbw-btn','Inspect exact bound / original LUMP');
            inspect.type='button';
            inspect.addEventListener('click',function(){root._openBoundLumpInspection(list);});
            b.appendChild(inspect);
        }
        var rows=Array.isArray(list.rows)?list.rows:[];
        if(!rows.length) b.appendChild(el('p','nsbw-meta',st==='binding'?'Processing…':'No binding rows. No artifact was produced for this entry.'));
        else{
            var tb=el('table','nsbw-table'), hr=el('tr');
            ['#','Name','Previous GT','','New GT','Target slot','Permissions','Status / error'].forEach(function(s){hr.appendChild(el('th',null,s));});
            var th=el('thead');th.appendChild(hr);tb.appendChild(th);var bd=el('tbody');
            rows.forEach(function(r){
                var tr=el('tr',r.status==='bound'?'':r.status==='unresolved'?'nsbw-row-unresolved':'nsbw-row-blocked');
                tr.appendChild(el('td',null,r.index==null?'':r.index));
                tr.appendChild(el('td',null,r.name||''));
                tr.appendChild(gtCell(r.previousGT,'none'));
                tr.appendChild(el('td',null,'→'));
                tr.appendChild(gtCell(r.newGT,'unresolved'));
                tr.appendChild(el('td',null,r.targetSlot==null?'—':r.targetSlot));
                tr.appendChild(el('td',null,r.permissions==null?'':r.permissions));
                tr.appendChild(el('td',null,(r.status||'blocked')+(r.reason?': '+r.reason:'')));
                bd.appendChild(tr);
            });
            tb.appendChild(bd);b.appendChild(tb);
        }
        // Symbolic CALL sites: exact original references and their outcome.
        var calls=Array.isArray(list.calls)?list.calls:[];
        if(calls.length){
            b.appendChild(el('p','nsbw-meta','Symbolic CALL sites (unresolved sites stay INVALID_OP and fault only if executed)'));
            var ct=el('table','nsbw-table'), ch=el('tr');
            ['Word','Reference','Row','Resolved as','Selector','Status / reason'].forEach(function(s){ch.appendChild(el('th',null,s));});
            var cth=el('thead');cth.appendChild(ch);ct.appendChild(cth);var cb=el('tbody');
            calls.forEach(function(c){
                var tr=el('tr',c.status==='bound'?'':c.status==='unresolved'?'nsbw-row-unresolved':'nsbw-row-blocked');
                tr.appendChild(el('td',null,c.word_offset==null?'':'+'+c.word_offset));
                tr.appendChild(el('td',null,c.full_name||''));
                tr.appendChild(el('td',null,c.row==null?'':c.row));
                tr.appendChild(el('td',null,c.object?(c.object+(c.method?' · '+c.method:' · default entry')):'—'));
                tr.appendChild(el('td',null,c.methodSelector==null?'—':c.methodSelector));
                tr.appendChild(el('td',null,(c.status||'unresolved')+(c.reason?': '+c.reason:'')));
                cb.appendChild(tr);
            });
            ct.appendChild(cb);b.appendChild(ct);
        }
        w.appendChild(b);
        w.addEventListener('pointerdown',function(){front(w);});
        w.addEventListener('focusin',function(){front(w);});
        w.addEventListener('keydown',function(e){if(e.key==='Escape'){e.stopPropagation();close(w);}});
        drag(w,t);
        return w;
    }
    function makeHeapWin(threadEntry,i){
        var id='nsbw-heap-'+i;
        var w=el('div','nsbw-win'); w.setAttribute('role','dialog'); w.setAttribute('aria-modal','false');
        w.setAttribute('aria-labelledby',id+'-t'); w.tabIndex=-1;
        var t=el('div','nsbw-title');
        var h=el('h2',null,'CR5 Heap — '+(threadEntry.threadName||'Boot.Thread')+' (NS['+threadEntry.threadSlot+'])');
        h.id=id+'-t'; t.appendChild(h); t.appendChild(el('span','nsbw-badge nsbw-bound','bound'));
        var x=el('button','nsbw-btn','Close'); x.type='button'; x.setAttribute('aria-label','Close '+h.textContent);
        x.addEventListener('click',function(){close(w);}); t.appendChild(x); w.appendChild(t);
        var b=el('div','nsbw-body');
        var totalWords=threadEntry.ranges.reduce(function(acc,r){return acc+(Number(r.words)||0);},0);
        b.appendChild(el('p','nsbw-reason',threadEntry.ranges.length+' reserved tuples ('+totalWords+' CR5 words) ordered by offset location.'));
        var tb=el('table','nsbw-table'), hr=el('tr');
        ['CR5 offset','Abstraction.Tuple','Words','Initial values'].forEach(function(s){hr.appendChild(el('th',null,s));});
        var th=el('thead');th.appendChild(hr);tb.appendChild(th);var bd=el('tbody');
        threadEntry.ranges.forEach(function(r){
            var tr=el('tr');
            tr.appendChild(el('td',null,formatOffsetSpan(r.offset,r.words)));
            tr.appendChild(el('td',null,r.qualifiedName));
            tr.appendChild(el('td',null,String(r.words)));
            var vals=Array.isArray(r.fields)?r.fields.map(function(f){return f.name+'='+f.initial;}).join(', '):'';
            tr.appendChild(el('td',null,vals));
            bd.appendChild(tr);
        });
        tb.appendChild(bd);b.appendChild(tb);w.appendChild(b);
        w.addEventListener('pointerdown',function(){front(w);});
        w.addEventListener('focusin',function(){front(w);});
        w.addEventListener('keydown',function(e){if(e.key==='Escape'){e.stopPropagation();close(w);}});
        drag(w,t);
        return w;
    }
    function closeAll(){
        wins.forEach(function(w){w.remove();}); wins=[];
        if(layer){layer.remove();layer=null;} if(bar){bar.remove();bar=null;}
    }
    function show(report){
        closeAll(); report=report||{};
        currentReport=report;
        var heapMap=setHeapMap(report);
        layer=el('div','nsbw-layer'); layer.setAttribute('aria-label','Namespace binding results');
        bar=el('div','nsbw-bar'); bar.setAttribute('role','region'); bar.setAttribute('aria-label','Binding results controls');
        bar.appendChild(el('strong',null,'Design binding results — not activated'));
        bar.appendChild(el('span',null,'Status: '+(['complete','partial','unresolved'].includes(report.status)?report.status:'blocked')+(report.installed?'':' · not installed')));
        var fp=el('code',null,shortFp(report.fingerprint)); fp.title=String(report.fingerprint||''); bar.appendChild(fp);
        var c=el('button','nsbw-btn','Cascade'); c.type='button'; c.addEventListener('click',cascade);
        var a=el('button','nsbw-btn','Close all'); a.type='button'; a.addEventListener('click',closeAll);
        bar.appendChild(c); bar.appendChild(a);
        var lists=Array.isArray(report.lists)?report.lists:[];
        lists.forEach(function(l,i){var w=makeWin(l||{},i);wins.push(w);layer.appendChild(w);});
        Object.keys(heapMap).forEach(function(k,idx){
            if(heapMap[k].ranges.length){
                var hw=makeHeapWin(heapMap[k],idx);
                wins.push(hw); layer.appendChild(hw);
            }
        });
        document.body.appendChild(layer); document.body.appendChild(bar);
        cascade();
        if(wins.length) wins[wins.length-1].focus(); else bar.appendChild(el('span',null,'No C-lists in report.'));
        return wins.length;
    }
    function invalidate(){
        currentReport=null; closeAll();
        var preview=document.getElementById('lumpHistoryPreviewModal');
        if(preview && preview.dataset.bindingInspection==='true' &&
                typeof root._closeLumpHistoryPreviewModal==='function')
            root._closeLumpHistoryPreviewModal();
    }
    function progress(event){
        if(event.type==='started'){
            if(layer && currentReport && currentReport.status==='binding') return;
            show({status:'binding',lists:[],installed:false});
            bar.querySelector('span').textContent='Checking selected artifacts…';
            bar.lastChild.textContent='Waiting for the first C-list…';
            bar.classList.add('nsbw-bar-progress'); bar.setAttribute('aria-live','polite');
            return;
        }
        if(!event.item) return;
        if(!layer) show({status:'binding',lists:[],installed:false});
        if(!wins.length && bar.lastChild.tagName==='SPAN') bar.lastChild.remove();
        bar.classList.remove('nsbw-bar-progress');
        var lists=currentReport.lists, index=lists.findIndex(function(l){return l.slot===event.item.slot;});
        if(index<0) index=lists.length;
        lists[index]=event.item;
        var old=wins.find(function(w){return w.dataset.slot===String(event.item.slot);});
        var w=makeWin(event.item,index); w.dataset.slot=String(event.item.slot);
        if(old){
            w.style.cssText=old.style.cssText;
            wins[wins.indexOf(old)]=w; old.replaceWith(w);
        }else{
            wins.push(w);layer.appendChild(w);cascade();
        }
        front(w);
        currentReport.fingerprint=event.fingerprint;
        var done=lists.filter(function(l){return l.status!=='binding';}).length;
        bar.querySelector('span').textContent='Binding '+done+' / '+event.total+' · save not yet confirmed';
        bar.querySelector('code').textContent=shortFp(event.fingerprint);
    }
    root.NamespaceBindingWindows={show:show,progress:progress,closeAll:closeAll,cascade:cascade,_hex:hex,
        invalidate:invalidate,setHeapMap:setHeapMap,ensureThreadHeapMap:ensureThreadHeapMap,
        getThreadHeapRanges:getThreadHeapRanges,getThreadHeapTuple:getThreadHeapTuple,
        getThreadHeapSnapshot:getThreadHeapSnapshot,
        exact:function(filename,hash){
            return currentReport ? currentReport.lists.filter(function(l){
                return l.filename===filename && l.sourceHash===hash && Array.isArray(l.boundWords);
            }) : [];
        }};
    if(root.addEventListener) root.addEventListener('resize',function(){if(wins.length)cascade();});
})(typeof window!=='undefined'?window:globalThis);
