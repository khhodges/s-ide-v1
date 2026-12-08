'use strict';
// Live, read-only UI inspection of the owner-requested PocketLab Namespace.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const crypto=require('node:crypto');
const {chromium}=require('@playwright/test');
const directory='generated-artifacts/pocketlab';
const creation=JSON.parse(fs.readFileSync(directory+'/creation.json','utf8'));
const base='https://'+process.env.REPLIT_DEV_DOMAIN+':5000';
(async()=>{
    const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/repl/tools/bin/chromium',
        args:['--no-sandbox','--disable-dev-shm-usage']});
    const attemptedWrites=[];
    try {
        const page=await browser.newPage({viewport:{width:1440,height:1000}});
        await page.route('**/*',route=>{
            const request=route.request();
            if(!['GET','HEAD','OPTIONS'].includes(request.method())){
                attemptedWrites.push(new URL(request.url()).pathname);return route.abort();
            }
            return route.continue();
        });
        const url=base+'/simulator/?debug=1&namespaceProfile=ascending&namespaceDesign='+
            creation.designId+'#namespace';
        await page.goto(url,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>window.NamespaceDesignV1?.state.designId===id&&
            !window.NamespaceDesignV1.state.loading&&window.NamespaceDesignV1.state.document?.rows.length===4,
            creation.designId,{timeout:45000});
        await page.getByRole('button',{name:'Inspect saved bindings',exact:true}).waitFor();
        const selected=await page.evaluate(()=>NamespaceSelection.current());
        assert.equal(selected,'namespace:copy:'+creation.designId);
        const body=await page.locator('body').innerText();
        assert(body.includes('PocketLab'));
        assert(body.includes('calculator.Pocket')&&body.includes('example.PocketV1'));
        await page.screenshot({path:directory+'/namespace.png'});
        await page.getByRole('button',{name:/Switch.*Memory Glass/}).click();
        const glass=page.frameLocator('iframe:visible');
        await glass.getByText('calculator.Pocket',{exact:true}).first().waitFor();
        await glass.getByText('example.PocketV1',{exact:false}).first().waitFor();
        await page.screenshot({path:directory+'/memory-glass.png'});
        await page.goto(url,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>window.NamespaceDesignV1?.state.designId===id&&
            !window.NamespaceDesignV1.state.loading,creation.designId,{timeout:45000});
        await page.getByRole('button',{name:'Inspect saved bindings',exact:true}).click();
        await page.locator('.nsbw-heap').first().waitFor({timeout:45000});
        assert.equal(await page.locator('.nsbw-heap').count(),2);
        const heaps=await page.locator('.nsbw-heap').allTextContents();
        assert(heaps.some(t=>t.includes('CR5 Heap — bound')&&t.includes('Boot.Thread (NS[2])')&&
            t.includes('CR5 words 0–23')&&t.includes('118 tuple accesses')&&
            t.includes('example.PocketV1.pv0')&&t.includes('+0..+1')));
        assert(heaps.some(t=>t.includes('CR5 Heap — bound')&&t.includes('Boot.Thread (NS[2])')&&
            t.includes('CR5 words 24–101')&&t.includes('656 tuple accesses')&&
            t.includes('calculator.Pocket.native0')&&t.includes('+24..+87')));
        assert(heaps.every(t=>t.includes('Reserved CR5 heap allocations')));
        const heapWin=page.locator('.nsbw-win').filter({hasText:'CR5 Heap — Boot.Thread (NS[2])'});
        await heapWin.waitFor({timeout:15000});
        const heapWinText=await heapWin.innerText();
        assert(heapWinText.includes('example.PocketV1.pv0')&&heapWinText.includes('calculator.Pocket.native0')&&heapWinText.includes('calculator.Pocket.native1'));
        assert(heapWinText.indexOf('example.PocketV1.pv0')<heapWinText.indexOf('calculator.Pocket.native0')&&
            heapWinText.indexOf('calculator.Pocket.native0')<heapWinText.indexOf('calculator.Pocket.native1'),
            'Thread CR5 Heap window must order abstractionName.tupleName by CR5 offset location');
        await page.screenshot({path:directory+'/heap-readiness.png'});
        const snapshot=await page.evaluate(async id=>{
            const response=await fetch('/api/namespace/design-v1?profile=ascending&binding_preview=1&design='+id,
                {cache:'no-store'});return response.json();
        },creation.designId);
        assert(snapshot.ok);
        assert.equal(snapshot.bindingReport.status,'complete');
        for(const item of snapshot.bindingReport.lists){
            assert(item.rows.every(r=>r.status==='bound'),'C-list rows resolve');
            assert(item.calls.every(r=>r.status==='bound'),'named methods resolve');
            assert.equal(item.tuples.status,'bound','heap reservations are bound');
            assert(Array.isArray(item.tuples.ranges)&&item.tuples.ranges.length>0,'heap ranges visible');
        }
        fs.writeFileSync(directory+'/inspection.json',JSON.stringify(snapshot,null,2)+'\n');
        await page.getByRole('button',{name:'Close all',exact:true}).click();
        await page.locator('[data-ns-slot="3"]').getByRole('button',{
            name:'Open assigned LUMP',exact:true}).click();
        await page.waitForFunction(()=>(document.getElementById('asmEditor')?.value||'')
            .includes('abstraction example.PocketV1 {'),{},{timeout:45000});
        const source=await page.locator('#asmEditor').inputValue();
        assert.equal(crypto.createHash('sha256').update(source).digest('hex'),
            'a09d986b0dbc2d0627c3097477e3d6aaac89fb8afb2f03dc5d0f00671b3219b8',
            'Namespace slot opens the exact saved caller source');
        await page.screenshot({path:directory+'/assigned-source.png'});
        assert.deepEqual(attemptedWrites,[],'inspection must not mutate designs or hardware');
        fs.writeFileSync(directory+'/browser-check.json',JSON.stringify({
            url,selected,attemptedWrites,namespaceVisible:true,
            heapReadinessVisible:true,heapBoundVisible:true,assignedSourceVerified:true,memoryGlassVisible:true,fpgaReady:false},null,2)+'\n');
        console.log('PASS PocketLab selected in IDE; exact assignments/source verified; both bound CR5 heap allocations inspectable; no writes');
    } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
