'use strict';
// Read-only live-library inspection. Never compiles, saves, binds or runs.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const crypto=require('node:crypto');
const {chromium}=require('@playwright/test');
const directory='generated-artifacts/pocket-library-publication';
const receipt=JSON.parse(fs.readFileSync(directory+'/receipt.json','utf8'));
const base='https://'+process.env.REPLIT_DEV_DOMAIN+':5000';
(async()=>{
    const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/repl/tools/bin/chromium',
        args:['--no-sandbox','--disable-dev-shm-usage']});
    const attemptedWrites=[],results=[];
    try {
        const page=await browser.newPage({viewport:{width:1280,height:900}});
        // If inspection unexpectedly attempts a mutation, block it, preserve
        // evidence and fail the check. No project auth is disabled.
        await page.route('**/*',route=>{
            const request=route.request();
            if(!['GET','HEAD','OPTIONS'].includes(request.method())) {
                attemptedWrites.push(new URL(request.url()).pathname);
                return route.abort();
            }
            return route.continue();
        });
        await page.goto(base+'/simulator/?debug=1#editor',{waitUntil:'domcontentloaded'});
        await page.waitForFunction(()=>typeof refreshEditorSavedLumps==='function');
        const summary=page.locator('#editorSavedLumpPicker summary');
        await summary.click();
        await page.selectOption('#editorSavedLumpSort','compiled');
        for(const artifact of receipt.artifacts)
            await page.getByRole('button',{name:artifact.name+' · v1',exact:true}).waitFor();
        await page.screenshot({path:directory+'/picker.png'});
        for(const artifact of receipt.artifacts) {
            if(!await page.locator('#editorSavedLumpPicker').evaluate(el=>el.open))await summary.click();
            await page.getByRole('button',{name:artifact.name+' · v1',exact:true}).click();
            await page.waitForFunction(name=>{
                const text=document.getElementById('asmEditor')?.value||'';
                const confirm=[...document.querySelectorAll('button')].some(b=>
                    b.textContent.trim()==='Confirm this change'&&b.getClientRects().length);
                return text.includes('abstraction '+name+' {')||confirm;
            },artifact.name,{timeout:45000});
            const confirm=page.getByRole('button',{name:'Confirm this change',exact:true});
            if(await confirm.isVisible())await confirm.click();
            await page.waitForFunction(name=>(document.getElementById('asmEditor')?.value||'')
                .includes('abstraction '+name+' {'),artifact.name,{timeout:45000});
            const source=await page.locator('#asmEditor').inputValue();
            const hash=crypto.createHash('sha256').update(source).digest('hex');
            assert.equal(hash,artifact.sourceSha256,artifact.name+' exact editor source');
            results.push({name:artifact.name,pickerVisible:true,exactEditorSource:true,sourceSha256:hash});
        }
        assert.deepEqual(attemptedWrites,[],'read-only opening attempted mutations');
        fs.writeFileSync(directory+'/picker-check.json',JSON.stringify({
            ideUrl:base+'/simulator/?debug=1#editor',results,attemptedWrites},null,2)+'\n');
        console.log('PASS live saved-LUMP picker and exact editor source for both v1 revisions; no write requests');
    } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
