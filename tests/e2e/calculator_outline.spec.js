'use strict';
const {test,expect}=require('@playwright/test');
const fs=require('node:fs');

test('Pocket named-value v1 example opens from source catalog without compilation or publication',async({page,request})=>{
    const sourcePath='simulator/cloomc/pocket_v1_named_values.cloomc';
    const source=fs.readFileSync(sourcePath,'utf8');
    const catalog=await request.get('/api/source-files');
    expect(catalog.status()).toBe(200);
    expect((await catalog.json()).files).toEqual(expect.arrayContaining([
        expect.objectContaining({path:sourcePath,abstraction:'example.PocketV1'})
    ]));
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>typeof showOpenFileDialog==='function');
    await page.locator('#asmEditor').fill('');
    await page.evaluate(()=>showOpenFileDialog());
    const dialog=page.locator('#openFileDialog');
    await expect(dialog).toBeVisible();
    await page.locator('#openFileSearch').fill('pocket_v1_named_values');
    await dialog.getByRole('button',{name:/Editable source · pocket_v1_named_values/}).click();
    await page.getByRole('button',{name:'Confirm this change',exact:true}).click();
    await expect(dialog).not.toBeVisible();
    await expect(page.locator('#asmEditor')).toHaveValue(source);
    await expect(page.locator('#langSelector')).toHaveValue('cloomc');
    expect(writes.filter(path=>/compile|lumps|namespace|portability|boot|wukong/.test(path))).toEqual([]);
});

test('Pocket private-state outline opens from source catalog without compilation or publication',async({page,request})=>{
    const source=fs.readFileSync('simulator/cloomc/Pocket.cloomc','utf8');
    const design=await request.get('/docs/reviews/pocket-v1-design.md');
    expect(design.status()).toBe(200);
    expect(await design.text()).toBe(fs.readFileSync(
        'docs/reviews/pocket-v1-design.md','utf8'));
    const catalog=await request.get('/api/source-files');
    expect(catalog.status()).toBe(200);
    const files=(await catalog.json()).files;
    expect(files).toEqual(expect.arrayContaining([
        expect.objectContaining({path:'simulator/cloomc/Pocket.cloomc',
            abstraction:'Pocket'})
    ]));
    expect(files.some(f=>f.path==='simulator/cloomc/Calculator.cloomc')).toBe(false);
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>typeof showOpenFileDialog==='function');
    await page.locator('#asmEditor').fill('');
    await page.evaluate(()=>showOpenFileDialog());
    const dialog=page.locator('#openFileDialog');
    await expect(dialog).toBeVisible();
    await page.locator('#openFileSearch').fill('Pocket');
    await dialog.getByRole('button',{name:/Editable source · Pocket/}).click();
    await page.getByRole('button',{name:'Confirm this change',exact:true}).click();
    await expect(dialog).not.toBeVisible();
    await expect(page.locator('#asmEditor')).toHaveValue(source);
    await expect(page.locator('#langSelector')).toHaveValue('cloomc');
    expect(writes.filter(path=>/compile|lumps|namespace|portability|boot|wukong/.test(path))).toEqual([]);
});

test('IDE exposes malformed Pocket named-value diagnostics and compiles valid example cleanly',async({page})=>{
    const source=fs.readFileSync('simulator/cloomc/pocket_v1_named_values.cloomc','utf8');
    const badSource=source.replace('halfTotal: Divide(total, 2),','goodsOnly: Divide(total, 2),');
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>window.IDEActions && typeof window.IDEActions.compile==='function');
    await page.locator('#langSelector').selectOption('cloomc');
    await page.locator('#asmEditor').fill(badSource);
    const badOutcome=await page.evaluate(()=>window.IDEActions.compile());
    expect(badOutcome.ok).toBe(false);
    const closeConsole=page.getByRole('button',{name:'Close — view output'});
    if(await closeConsole.isVisible()) await closeConsole.click();
    const errPanel=page.locator('#asmErrorPanel');
    await expect(errPanel).toBeVisible();
    await expect(errPanel).toContainText('Duplicate Set destination.');
    await expect(errPanel).toContainText(/Line \d+:/);

    await page.locator('#asmEditor').fill(source);
    const goodOutcome=await page.evaluate(()=>window.IDEActions.compile());
    if(await closeConsole.isVisible()) await closeConsole.click();
    expect(goodOutcome.ok).toBe(true);
    await expect(errPanel).toBeHidden();
    const consoleText=await page.locator('#editorConsole').innerText();
    expect(consoleText).toContain('Pocket v1 Named Values Contract:');
    expect(consoleText).toContain('price, quantity, delivery, total, goodsOnly, halfTotal, deliveryCredit');
    expect(consoleText).toContain('Calculate() → Text');
    expect(consoleText).toContain('Division by zero');
    expect(consoleText).toContain('no implicit device write');
    expect(writes.filter(path=>/lumps|namespace|portability|boot|wukong/.test(path))).toEqual([]);
});

test('IDE serves Pocket Display review report and decodes named results and ordinary errors without raw registers',async({page,request})=>{
    const reportPath='docs/reviews/pocket-display-and-example-results.md';
    const report=await request.get('/' + reportPath);
    expect(report.status()).toBe(200);
    expect(await report.text()).toBe(fs.readFileSync(reportPath,'utf8'));

    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>window.PocketValues && typeof window.PocketValues.summarizeRun==='function');
    const summary=await page.evaluate(()=>{
        const fields=['price','quantity','delivery','total','goodsOnly','halfTotal','deliveryCredit'];
        const heapWords=[
            0x34000212,0x55000000,
            0x24000030,0x00000000,
            0x3e000110,0x00000000,
            0x31000238,0x65000000,
            0x38000237,0x65000000,
            0x20000219,0x32500000,
            0x29100110,0x00000000,
        ];
        const okDr=[0,0,0x9d333836,0x2e350000,0x82000000,0,0x82000000,0,5];
        const errDr=[0,3,0,0,0,0,0,0,0];
        return {
            okRun: window.PocketValues.summarizeRun(fields, heapWords, okDr, {resultType:'Text'}),
            errRun: window.PocketValues.summarizeRun(fields, heapWords, errDr, {resultType:'Text'}),
        };
    });
    expect(summary.okRun.ok).toBe(true);
    expect(summary.okRun.statusLabel).toBe('Success');
    expect(summary.okRun.returnedText.text).toBe('386.5');
    expect(summary.okRun.namedValues.map(v=>[v.name,v.text])).toEqual([
        ['price','125.5'],['quantity','3'],['delivery','10'],['total','386.5'],
        ['goodsOnly','376.5'],['halfTotal','193.25'],['deliveryCredit','-10'],
    ]);
    expect(summary.errRun.ok).toBe(false);
    expect(summary.errRun.statusCode).toBe(3);
    expect(summary.errRun.statusLabel).toBe('Division by zero');
    expect(summary.errRun.returnedText).toBeNull();
});

test('Open saved LUMP reopens exact v1 calculator.Pocket and example.PocketV1 without writes and serves verification report',async({page,request})=>{
    const crypto=require('node:crypto');
    const reportPath='docs/reviews/pocket-saved-lump-verification.md';
    const report=await request.get('/' + reportPath);
    expect(report.status()).toBe(200);
    expect(await report.text()).toBe(fs.readFileSync(reportPath,'utf8'));

    const artifacts=[
        {
            name:'calculator.Pocket',
            sourcePath:'simulator/cloomc/calculator_pocket_native.cloomc',
            binaryHash:'a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544',
        },
        {
            name:'example.PocketV1',
            sourcePath:'simulator/cloomc/pocket_v1_named_values.cloomc',
            binaryHash:'89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36',
        },
    ];
    for(const item of artifacts){
        const latest=await request.get('/api/lumps/latest-primary/' + encodeURIComponent(item.name));
        expect(latest.status()).toBe(200);
        const body=await latest.json();
        const expectedSource=fs.readFileSync(item.sourcePath,'utf8');
        expect(body.source).toBe(expectedSource);
        expect(body.verified_bundle_source).toBe(true);
        const buf=Buffer.alloc(body.words.length*4);
        body.words.forEach((w,i)=>buf.writeUInt32BE(w>>>0,i*4));
        expect(crypto.createHash('sha256').update(buf).digest('hex')).toBe(item.binaryHash);
    }

    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>typeof refreshEditorSavedLumps==='function');
    const picker=page.locator('#editorSavedLumpPicker');
    const summary=page.locator('#editorSavedLumpPicker summary');
    await summary.click();
    await page.selectOption('#editorSavedLumpSort','compiled');
    for(const item of artifacts){
        await expect(page.getByRole('button',{name:item.name+' · v1',exact:true})).toBeVisible();
    }
    for(const item of artifacts){
        if(!await picker.evaluate(el=>el.open)) await summary.click();
        await page.getByRole('button',{name:item.name+' · v1',exact:true}).click();
        await page.waitForFunction(name=>{
            const text=document.getElementById('asmEditor')?.value||'';
            const confirm=[...document.querySelectorAll('button')].some(b=>
                b.textContent.trim()==='Confirm this change'&&b.getClientRects().length);
            return text.includes('abstraction '+name+' {')||confirm;
        },item.name,{timeout:45000});
        const confirm=page.getByRole('button',{name:'Confirm this change',exact:true});
        if(await confirm.isVisible()) await confirm.click();
        await page.waitForFunction(name=>(document.getElementById('asmEditor')?.value||'')
            .includes('abstraction '+name+' {'),item.name,{timeout:45000});
        const expectedSource=fs.readFileSync(item.sourcePath,'utf8');
        await expect(page.locator('#asmEditor')).toHaveValue(expectedSource);
    }
    expect(writes).toEqual([]);
});
